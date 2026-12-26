"""scripts/test-commands.py: is a command a test run, and is it the whole suite again?"""

import importlib.machinery
import importlib.util
import sys
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "plugins/v1rus-core/scripts/test-commands.py"
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("test_commands", str(PATH))
tc = importlib.util.module_from_spec(importlib.util.spec_from_loader("test_commands", loader))
loader.exec_module(tc)

RUNS = """cargo test -p cart
cargo +nightly --locked test
cargo clippy --workspace && cargo nextest run --workspace
CI=1 timeout 600 cargo nextest run 2>&1 | tail -50
go test ./...
./gradlew :app:testDebugUnitTest
./gradlew build
./gradlew detekt check
mvn -q verify
dotnet test src/Shop.sln
npm test
npm run test:unit
npm run lint && npm run test
pnpm --filter web test
pnpm exec vitest run
yarn workspace web test
npx playwright test
turbo run test
nx affected -t test
python3 -m pytest tests/test_cart.py
uv run pytest -q
python3 -m unittest discover -s tests
flutter test
swift test
make check
just test
bash scripts/run-tests.sh
bash -c 'cd app && npm test'
xcodebuild -scheme App test
mix test"""

BUILDS = """true
cargo check -p cart --all-targets
cargo clippy --workspace --tests -- -D warnings
cargo nextest run --no-run
cargo test --no-run -p cart
go build ./... && go vet ./...
go test -run '^$' ./...
./gradlew :app:compileDebugUnitTestKotlin
./gradlew :app:assembleDebug testClasses lintDebug
./gradlew build -x test
mvn -q package -DskipTests
dotnet build
npm run build && npm run typecheck
pnpm --filter test-utils build
npx tsc --noEmit -p tests/tsconfig.json
nx build test-utils
swift build --build-tests
xcodebuild -scheme App build-for-testing
flutter analyze test
ruff check tests && mypy tests
python3 -m compileall src tests
bash scripts/build-tests.sh
make -C tests build
eslint test/"""


class TestCommands(unittest.TestCase):
    def test_test_runs_and_builds_of_every_stack(self):
        for cmd in RUNS.splitlines():
            self.assertTrue(tc.runs_tests(cmd), cmd)
        for cmd in BUILDS.splitlines():
            self.assertFalse(tc.runs_tests(cmd), cmd)

    def test_the_whole_suite_in_another_form_and_a_part_of_it(self):
        suite = "cargo clippy --workspace --locked -- -D warnings && cargo nextest run --workspace --locked"
        for cmd in (suite, "cargo nextest run --workspace", "cargo nextest run --no-fail-fast 2>&1 | tail -40", "cd /repo && cargo nextest run"):
            self.assertTrue(tc.runs_whole(cmd, suite), cmd)
        for cmd in ("cargo nextest run -p cart", "cargo nextest run --workspace cart_total", "cargo clippy --workspace",
                    "cargo nextest run --workspace -E 'test(total)'", "cd cart && cargo nextest run", "cargo nextest run --lib"):
            self.assertFalse(tc.runs_whole(cmd, suite), cmd)
        self.assertFalse(tc.runs_whole("./gradlew test --tests=CartTest", "./gradlew test"))
        self.assertFalse(tc.runs_whole("pytest --lf", "pytest"))
        self.assertTrue(tc.runs_whole("./ci.sh | cat", "./ci.sh"))          # a script of the project's own
        self.assertFalse(tc.runs_whole("./ci.sh cart", "./ci.sh"))
        self.assertFalse(tc.runs_whole("anything", None))
        self.assertTrue(tc.runs_whole("bash -lc 'cd /repo && pytest -x'", "pytest"))
        self.assertFalse(tc.runs_whole("cat > notes.md <<'EOF'\npytest\nEOF\ngit add notes.md; git commit -m 'run pytest'", "pytest"))

    def test_shell_plumbing_is_no_test_run_and_hides_none(self):
        guards = ('test -n "$DB_URL"', "test -d dir", "[ -x scripts/test.sh ]", "[[ -f tests/a.sh ]]", "cd tests", "export TEST=1", "set -euo pipefail",
                  "bash -n scripts/demo-e2e.sh", "sh -eun scripts/test.sh", "command -v pytest >/dev/null", "which jest", "node --check tests/run.test.js",
                  "cargo nextest --version", "! test -e x", "source scripts/test-env.sh")
        whole, one = "cargo nextest run --workspace", "cargo nextest run -p a one_test"
        for g in guards:
            self.assertFalse(tc.runs_tests(g), g)
            self.assertFalse(tc.runs_tests(g + " && cargo check -p x"), g)
            self.assertTrue(tc.runs_tests(g + " && " + one), g)
            self.assertFalse(tc.runs_whole("%s && %s" % (g, one), "%s && %s" % (g, whole)), g)
            self.assertFalse(tc.runs_whole(g + " && ./other.sh", g + " && ./ci.sh"), g)
        for g in ('test -n "$DB_URL"', "export TEST=1", "bash -n scripts/demo-e2e.sh"):
            self.assertTrue(tc.runs_whole(whole, "%s && %s" % (g, whole)), g)
            self.assertTrue(tc.runs_whole("%s && %s" % (g, whole), whole), g)
            self.assertTrue(tc.runs_whole("./ci.sh | cat", g + " && ./ci.sh"), g)
            self.assertFalse(tc.contains("%s && %s" % (g, whole), "%s && %s" % (g, "./e2e.sh")), g)
        self.assertFalse(tc.runs_whole("cd /x/b && ./ci.sh", "cd /x/a && ./ci.sh"))
        for cmd in ("if [ -d a ]; then cargo check; else cargo test; fi", "./test", "scripts/test -x", "bash scripts/test.sh -n", "bash -c 'test -d a && pytest'"):
            self.assertTrue(tc.runs_tests(cmd), cmd)

    def test_slow_tests_chosen_by_an_option_are_not_in_the_suite(self):
        for suite, slow in (("cargo test --workspace", "cargo test --workspace -- --ignored"), ("go test -short ./...", "go test ./..."),
                            ("cargo nextest run", "cargo nextest run --run-ignored=only"), ("go test ./...", "go test -tags=slow ./..."),
                            ("pytest", "pytest --runslow"), ("npm test", "npm run e2e"), ("cd app && npm test", "cd e2e && npm test"),
                            ("./ci.sh", "export SLOW=1 && ./ci.sh"), ("pytest", "RUN_SLOW=1 pytest"), ("./gradlew check", "./gradlew connectedCheck")):
            self.assertFalse(tc.contains(suite, slow), slow)
        for suite, slow in (("ruff check . && pytest && pytest --runslow", "pytest --runslow"), ("npm test", "npm test"), ("./ci.sh && ./e2e.sh", "./e2e.sh"),
                            ("npm test && npm run e2e", "npm run build && npm run e2e"), ("npm test && cd e2e && npm test", "cd e2e && npm test")):
            self.assertTrue(tc.contains(suite, slow), slow)

    def test_a_wrapper_gives_itself_away_by_its_output(self):
        for out in ("test result: ok. 12 passed; 0 failed", "     Summary [   0.01s] 5 tests run: 5 passed, 0 skipped", "Tests:       2 failed, 5 passed, 7 total",
                    "===== 3 passed in 0.12s =====", "Ran 4 tests in 0.003s", "ok  \texample.com/cart\t0.004s"):
            self.assertTrue(tc.says_tests_ran("Compiling\n" + out), out)
        for out in ("", "BUILD SUCCESSFUL in 3s", "3 files passed the lint", "test result: ok. 0 passed; 0 failed"):
            self.assertFalse(tc.says_tests_ran(out), out)


if __name__ == "__main__":
    unittest.main()
