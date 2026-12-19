import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from update_rosha_market import is_rate_limit_error


class RoshRateLimitTests(unittest.TestCase):
    def test_http_429_is_classified_as_rate_limit(self):
        response = Mock(status_code=429)
        self.assertTrue(is_rate_limit_error(requests.HTTPError(response=response)))

    def test_http_403_is_not_classified_as_rate_limit(self):
        response = Mock(status_code=403)
        self.assertFalse(is_rate_limit_error(requests.HTTPError(response=response)))

    def test_non_http_errors_are_not_rate_limits(self):
        self.assertFalse(is_rate_limit_error(TimeoutError("deadline")))


if __name__ == "__main__":
    unittest.main()
