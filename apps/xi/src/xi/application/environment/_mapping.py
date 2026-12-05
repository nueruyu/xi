from ...domain.environment import Environment
from ._dto import EnvironmentDTO


def environment_dto(environment: Environment) -> EnvironmentDTO:
    return EnvironmentDTO(
        id=environment.id.value,
        name=environment.spec.name,
        image=environment.spec.image,
        environment_policy=environment.spec.policy,
        https_hosts=list(environment.spec.https_hosts),
        repositories=[repo.slug for repo in environment.spec.repositories],
    )
