from dataclasses import dataclass

from .._ids import InstructionId


@dataclass(frozen=True, slots=True)
class Instruction:
    id: InstructionId
    prompt: str
    created_at: str

    def __post_init__(self) -> None:
        prompt = self.prompt.strip()
        if not prompt:
            raise ValueError("Enter an instruction.")
        object.__setattr__(self, "prompt", prompt)
