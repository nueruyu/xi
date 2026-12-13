from ..repository_targets import BranchTarget as ManagedBranch
from ..repository_targets import PullRequestTarget as ManagedPullRequest

ManagedTarget = ManagedBranch | ManagedPullRequest
