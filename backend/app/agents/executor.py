
import time
from urllib.parse import quote, urlparse

import httpx

from app.models import TestCase, TestResult

DEFAULT_ALLOWED_HOSTS = {"localhost", "127.0.0.1"}

USERS = {
    "valid": ("user@test.com", "pass1234"),
    "other_user": ("admin@test.com", "admin1234"),
}

LOGIN_PATH = "/login"
RESET_PATH = "/reset"
CART_PATH = "/cart"
ORDERS_PATH = "/orders"

SETUP_ITEM = {"product_id": 1, "quantity": 2}
INVALID_TOKEN = "invalid-token-xyz"


class Executor:
    def __init__(
        self,
        base_url: str,
        extra_hosts=(),
        timeout: float = 10.0,
        perf_runs: int = 10,
    ):
        host = urlparse(base_url).hostname
        allowed = DEFAULT_ALLOWED_HOSTS | set(extra_hosts)

        if host not in allowed:
            raise PermissionError(
                f"Host '{host}' is not allowed. "
                "Only test applications you own or are authorized to test."
            )

        self.client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
        )
        self.perf_runs = max(1, perf_runs)

    def close(self):
        self.client.close()

    def _login(self, who: str) -> str:
        email, password = USERS[who]
        response = self.client.post(
            LOGIN_PATH,
            json={"email": email, "password": password},
        )
        response.raise_for_status()
        return response.json()["token"]

    def _prepare(self) -> dict:
        response = self.client.post(RESET_PATH)
        response.raise_for_status()

        return {
            "valid": self._login("valid"),
            "other_user": self._login("other_user"),
        }

    def _run_setup(self, steps: list[str], token: str) -> dict:
        ctx = {"cart": {}, "order_id": None}
        headers = {"Authorization": f"Bearer {token}"}

        if "fill_cart" in steps or "create_order" in steps:
            self.client.post(
                CART_PATH,
                json=SETUP_ITEM,
                headers=headers,
            )
            ctx["cart"] = {
                str(SETUP_ITEM["product_id"]): SETUP_ITEM["quantity"]
            }

        if "create_order" in steps:
            response = self.client.post(
                ORDERS_PATH,
                headers=headers,
            )
            response.raise_for_status()
            ctx["order_id"] = response.json().get("order_id")

        return ctx

    @staticmethod
    def _headers(auth: str, tokens: dict) -> dict:
        if auth == "none":
            return {}

        if auth == "invalid":
            return {"Authorization": f"Bearer {INVALID_TOKEN}"}

        return {"Authorization": f"Bearer {tokens[auth]}"}

    @staticmethod
    def _path(case: TestCase, order_id) -> str:
        path = case.path

        for name, value in case.path_params.items():
            if value == "{{order_id}}":
                value = order_id

            path = path.replace(
                "{" + name + "}",
                quote(str(value), safe=""),
            )

        return path

    def _timed(self, method, path, **kwargs):
        start = time.perf_counter()
        response = self.client.request(method, path, **kwargs)
        elapsed = (time.perf_counter() - start) * 1000
        return response, elapsed

    def run_test(self, case: TestCase) -> TestResult:
        result = TestResult(
            test_id=case.id,
            endpoint=case.endpoint,
            name=case.name,
            category=case.category,
            source=case.source,
            method=case.method,
            auth=case.auth,
            request_body=case.body,
            expected_status=case.expected_status,
        )

        try:
            tokens = self._prepare()
            ctx = self._run_setup(case.setup, tokens["valid"])
            result.setup_cart = ctx["cart"]

            path = self._path(case, ctx["order_id"])

            kwargs = {
                "headers": self._headers(case.auth, tokens),
                "params": case.query or None,
            }

            if case.body is not None:
                kwargs["json"] = case.body

            response, ms = self._timed(
                case.method,
                path,
                **kwargs,
            )

            timings = [ms]

            if case.category == "happy" and case.method == "GET":
                for _ in range(self.perf_runs - 1):
                    _, elapsed = self._timed(
                        case.method,
                        path,
                        **kwargs,
                    )
                    timings.append(elapsed)

            try:
                body = response.json()
            except ValueError:
                body = response.text[:500]

            result.url = str(response.request.url)
            result.actual_status = response.status_code
            result.status_match = (
                response.status_code == case.expected_status
            )
            result.response_time_ms = round(ms, 1)
            result.timings_ms = [
                round(t, 1) for t in timings
            ]
            result.response_body = body

        except Exception as error:
            result.error = (
                f"{type(error).__name__}: {error}"
            )

        return result

    def run_all(self, cases: list[TestCase]) -> list[TestResult]:
        results = []

        for case in cases:
            result = self.run_test(case)

            if result.error:
                flag = "ERR "
            elif result.status_match:
                flag = "OK  "
            else:
                flag = "DIFF"

            print(
                f"{case.id} {flag} {case.endpoint:26} "
                f"{case.name[:34]:34} "
                f"exp={case.expected_status} "
                f"got={result.actual_status} "
                f"{result.response_time_ms:.0f}ms"
            )

            results.append(result)

        return results
