from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SessionId:
    value: str


@dataclass(frozen=True, slots=True)
class RunId:
    value: str


@dataclass(frozen=True, slots=True)
class InstructionId:
    value: str


@dataclass(frozen=True, slots=True)
class OutputId:
    value: str
