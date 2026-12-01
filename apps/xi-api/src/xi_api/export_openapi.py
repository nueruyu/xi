"""Export the public HTTP schema and typed Server-Sent Events payloads."""

import json

from pydantic import TypeAdapter
from xi_core.application.run import GenerationPreview

from .main import create_app


def main() -> None:
    schema = create_app(start_worker=False).openapi()
    # The response is an event stream, not a JSON document. Include the preview
    # payload as a component so the generated client can type each SSE message.
    schema["components"]["schemas"]["GenerationPreview"] = TypeAdapter(
        GenerationPreview
    ).json_schema(mode="serialization")
    print(json.dumps(schema))


if __name__ == "__main__":
    main()
