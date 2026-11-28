# -*- coding: utf-8 -*-

import json
import os
import subprocess
import sys
import unittest

from oss2.utils import iso8601_to_date


CONVERSION_SCRIPT = '''
from oss2.utils import date_to_iso8601, iso8601_to_date
values = ['2026-01-01T00:00:00.000Z', '2024-02-29T23:59:59.000Z',
          '2025-12-31T23:59:59.000Z']
dates = [iso8601_to_date(value) for value in values]
result = [list(map(str, dates)), list(map(date_to_iso8601, dates))]
'''

LIFECYCLE_SCRIPT = '''
import xml.etree.ElementTree as ElementTree
from oss2.models import GetBucketLifecycleResult
from oss2.xml_utils import parse_get_bucket_lifecycle, to_put_bucket_lifecycle
from unittests.common import MockResponse

body = """<LifecycleConfiguration>
  <Rule>
    <ID>expiration</ID><Prefix>logs/</Prefix><Status>Enabled</Status>
    <Expiration><Date>2026-01-01T00:00:00.000Z</Date></Expiration>
  </Rule>
  <Rule>
    <ID>created-before</ID><Prefix>archive/</Prefix><Status>Enabled</Status>
    <Expiration>
      <CreatedBeforeDate>2024-02-29T00:00:00.000Z</CreatedBeforeDate>
    </Expiration>
    <AbortMultipartUpload>
      <CreatedBeforeDate>2025-12-31T00:00:00.000Z</CreatedBeforeDate>
    </AbortMultipartUpload>
    <Transition>
      <StorageClass>IA</StorageClass>
      <CreatedBeforeDate>2025-06-01T00:00:00.000Z</CreatedBeforeDate>
    </Transition>
  </Rule>
</LifecycleConfiguration>"""
parsed = GetBucketLifecycleResult(MockResponse(200, {}, body))
parse_get_bucket_lifecycle(parsed, body)
first, second = parsed.rules
dates = [first.expiration.date, second.expiration.created_before_date,
         second.abort_multipart_upload.created_before_date,
         second.storage_transitions[0].created_before_date]
serialized = ElementTree.fromstring(to_put_bucket_lifecycle(parsed))
paths = ['Rule/Expiration/Date', 'Rule/Expiration/CreatedBeforeDate',
         'Rule/AbortMultipartUpload/CreatedBeforeDate',
         'Rule/Transition/CreatedBeforeDate']
result = [list(map(str, dates)),
          [serialized.find(path).text for path in paths]]
'''


class TestLifecycleDates(unittest.TestCase):
    def run_in_timezone(self, timezone, script):
        # A fresh process also applies TZ on Windows, which has no time.tzset.
        env = os.environ.copy()
        env['TZ'] = timezone
        project_root = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))
        preamble = '''
import calendar, datetime, json, time
if hasattr(time, 'tzset'):
    time.tzset()
timestamp = calendar.timegm((2026, 1, 1, 0, 0, 0))
local_clock = datetime.datetime.fromtimestamp(timestamp).isoformat()
'''
        output = subprocess.check_output(
            [sys.executable, '-c', preamble + script +
             '\nprint(json.dumps([local_clock, result]))'],
            env=env, cwd=project_root)
        local_clock, result = json.loads(output)
        self.assertEqual(local_clock, {
            'UTC0': '2026-01-01T00:00:00',
            'PST8': '2025-12-31T16:00:00',
            'JST-9': '2026-01-01T09:00:00',
        }[timezone])
        return result

    def check_conversion(self, timezone):
        self.assertEqual(self.run_in_timezone(timezone, CONVERSION_SCRIPT), [
            ['2026-01-01', '2024-02-29', '2025-12-31'],
            ['2026-01-01T00:00:00.000Z', '2024-02-29T00:00:00.000Z',
             '2025-12-31T00:00:00.000Z'],
        ])

    def check_lifecycle(self, timezone):
        self.assertEqual(self.run_in_timezone(timezone, LIFECYCLE_SCRIPT), [
            ['2026-01-01', '2024-02-29', '2025-12-31', '2025-06-01'],
            ['2026-01-01T00:00:00.000Z', '2024-02-29T00:00:00.000Z',
             '2025-12-31T00:00:00.000Z', '2025-06-01T00:00:00.000Z'],
        ])

    def test_conversion_utc(self):
        self.check_conversion('UTC0')

    def test_conversion_west_of_utc(self):
        self.check_conversion('PST8')

    def test_conversion_east_of_utc(self):
        self.check_conversion('JST-9')

    def test_lifecycle_roundtrip_utc(self):
        self.check_lifecycle('UTC0')

    def test_lifecycle_roundtrip_west_of_utc(self):
        self.check_lifecycle('PST8')

    def test_lifecycle_roundtrip_east_of_utc(self):
        self.check_lifecycle('JST-9')

    def test_invalid_dates_are_rejected(self):
        for value in ('not-a-date', '2025-02-29T00:00:00.000Z',
                      '2026-13-01T00:00:00.000Z'):
            with self.assertRaises(ValueError):
                iso8601_to_date(value)


if __name__ == '__main__':
    unittest.main()
