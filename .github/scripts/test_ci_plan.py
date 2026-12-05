import unittest

from ci_plan import select


def project(
    id: str, ecosystem: str, root: str, module: str | None = None
) -> dict[str, object]:
    return {
        "id": id,
        "ecosystems": [ecosystem],
        "root": root,
        "options": {"module": module},
    }


class PlanTest(unittest.TestCase):
    def test_web_only(self) -> None:
        result = select(
            {"full": False, "projects": [project("xi-web", "npm", "apps/xi-web")]}
        )
        self.assertTrue(result["web"])
        self.assertTrue(result["e2e"])
        self.assertFalse(result["python"])
        self.assertFalse(result["schema"])

    def test_python_only(self) -> None:
        result = select(
            {"full": False, "projects": [project("xi", "python", "apps/xi", "xi")]}
        )
        self.assertTrue(result["python"])
        self.assertTrue(result["schema"])
        self.assertFalse(result["web"])
        self.assertFalse(result["e2e"])
        self.assertEqual(result["pytest_args"], ["apps/xi/tests", "evals", "--cov=xi"])

    def test_api_schema_without_python_tests(self) -> None:
        result = select(
            {
                "full": False,
                "projects": [
                    project("@xi/api-client", "npm", "packages/xi-api-client")
                ],
            }
        )
        self.assertTrue(result["schema"])
        self.assertFalse(result["python"])

    def test_full_and_empty(self) -> None:
        for full in (False, True):
            result = select({"full": full, "projects": []})
            self.assertTrue(
                all(result[key] == full for key in ("python", "schema", "web", "e2e"))
            )


if __name__ == "__main__":
    unittest.main()
