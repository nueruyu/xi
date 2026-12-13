from collections.abc import Iterator
from dataclasses import dataclass

from graphql import (
    GraphQLError,
    OperationType,
    get_operation_ast,
    parse,
    print_ast,
    value_from_ast_untyped,
)
from graphql.language import (
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    InlineFragmentNode,
    NameNode,
    SelectionSetNode,
)
from pydantic import TypeAdapter

from ._writes import GRAPH_WRITE_MUTATIONS

_MAX_GRAPHQL_TOKENS = 16_000


@dataclass(frozen=True)
class GraphMutation:
    name: str
    inputs: dict[str, object]
    response_key: str


@dataclass(frozen=True)
class GraphRequest:
    repositories: tuple[str, ...]
    mutation: GraphMutation | None = None


def classify_graphql(
    query: str, variables: dict[str, object], operation_name: str | None = None
) -> GraphRequest:
    """Identify repository roots or one supported mutation. GitHub evaluates the result selection."""
    try:
        document = parse(query, max_tokens=_MAX_GRAPHQL_TOKENS)
    except (GraphQLError, RecursionError) as exc:
        raise ValueError("Invalid GraphQL document.") from exc
    op = get_operation_ast(document, operation_name)
    if op is None:
        raise ValueError("Select one GraphQL operation.")
    effective_variables = {
        v.variable.name.value: value_from_ast_untyped(v.default_value)
        for v in op.variable_definitions or ()
        if v.default_value is not None
    }
    effective_variables.update(variables)
    fragments = {
        item.name.value: item
        for item in document.definitions
        if isinstance(item, FragmentDefinitionNode)
    }

    def roots(selection: SelectionSetNode, visited: set[str]) -> Iterator[FieldNode]:
        for part in selection.selections:
            if isinstance(part, FieldNode):
                yield part
            elif isinstance(part, InlineFragmentNode):
                yield from roots(part.selection_set, visited)
            elif isinstance(part, FragmentSpreadNode):
                key = part.name.value
                if key not in fragments:
                    raise ValueError("Undefined GraphQL fragment.")
                if key not in visited:
                    visited.add(key)
                    yield from roots(fragments[key].selection_set, visited)

    def arguments(field: FieldNode) -> dict[str, object]:
        return {
            a.name.value: value_from_ast_untyped(a.value, effective_variables)
            for a in field.arguments
        }

    if op.operation == OperationType.MUTATION:
        selections = op.selection_set.selections
        if (
            len(selections) != 1
            or not isinstance(selections[0], FieldNode)
            or selections[0].name.value not in GRAPH_WRITE_MUTATIONS
        ):
            raise ValueError("This GitHub mutation is not enabled.")
        field = selections[0]
        if (
            op.directives
            or field.directives
            or any(v.default_value for v in op.variable_definitions or ())
        ):
            raise ValueError("Use explicit inputs for a GitHub mutation.")
        value = arguments(field).get("input")
        if not isinstance(value, dict):
            raise ValueError("Missing GitHub mutation input.")
        return GraphRequest(
            (),
            GraphMutation(
                field.name.value,
                TypeAdapter(dict[str, object]).validate_python(value),
                field.alias.value if field.alias is not None else field.name.value,
            ),
        )
    if op.operation != OperationType.QUERY:
        raise ValueError("Unsupported GitHub operation.")
    repos: list[str] = []
    for field in roots(op.selection_set, set()):
        if field.name.value == "repository":
            args = arguments(field)
            owner, name = args.get("owner"), args.get("name")
            if (
                not isinstance(owner, str)
                or not isinstance(name, str)
                or "/" in owner
                or "/" in name
            ):
                raise ValueError("Specify the owner and name of the repository.")
            repos.append(f"{owner}/{name}".lower())
    return GraphRequest(tuple(dict.fromkeys(repos)))


def with_pull_request_receipt(
    query: str, operation_name: str | None, receipt_key: str
) -> str:
    document = parse(query, max_tokens=_MAX_GRAPHQL_TOKENS)
    operation = get_operation_ast(document, operation_name)
    assert operation is not None
    field = operation.selection_set.selections[0]
    assert isinstance(field, FieldNode) and field.selection_set is not None
    field.selection_set = SelectionSetNode(
        selections=(
            *field.selection_set.selections,
            FieldNode(
                alias=NameNode(value=receipt_key),
                name=NameNode(value="pullRequest"),
                selection_set=SelectionSetNode(
                    selections=(FieldNode(name=NameNode(value="number")),)
                ),
            ),
        )
    )
    return print_ast(document)
