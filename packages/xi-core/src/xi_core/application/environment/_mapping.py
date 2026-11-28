from ...domain.environment import Environment
from ._dto import EnvironmentDTO


def environment_dto(environment: Environment) -> EnvironmentDTO:
    return EnvironmentDTO(
        id=environment.id.value,
        name=environment.spec.name,
        image=environment.spec.image,
        repository_policy=environment.spec.repository_policy,
        https_hosts=list(environment.spec.https_hosts),
        repositories=[repo.slug for repo in environment.spec.repositories],
    )
