from collections.abc import Iterator
from dataclasses import dataclass

from graphql import (
    GraphQLError,
    OperationType,
    get_operation_ast,
    parse,
    value_from_ast_untyped,
)
from graphql.language import (
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    InlineFragmentNode,
    SelectionSetNode,
)
from pydantic import TypeAdapter

_MAX_GRAPHQL_TOKENS = 16_000


@dataclass(frozen=True)
class GraphRequest:
    repositories: tuple[str, ...]
    create: dict[str, object] | None = None


def classify_graphql(
    query: str, variables: dict[str, object], operation_name: str | None = None
) -> GraphRequest:
    """Identify repository roots or one creation. GitHub evaluates the result selection."""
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
            or selections[0].name.value != "createPullRequest"
        ):
            raise ValueError("Only pull request creation is enabled.")
        field = selections[0]
        if (
            op.directives
            or field.directives
            or any(v.default_value for v in op.variable_definitions or ())
        ):
            raise ValueError("Use explicit inputs for a pull request.")
        value = arguments(field).get("input")
        if not isinstance(value, dict):
            raise ValueError("Missing pull request input.")
        return GraphRequest((), TypeAdapter(dict[str, object]).validate_python(value))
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
