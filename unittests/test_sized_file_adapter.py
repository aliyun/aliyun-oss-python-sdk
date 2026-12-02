# -*- coding: utf-8 -*-

import io
import unittest

from oss2.utils import SizedFileAdapter


class ShortReader(io.BytesIO):
    def read(self, size=-1):
        if size is None or size < 0:
            size = 3
        return super(ShortReader, self).read(min(size, 3))


class TestSizedFileAdapter(unittest.TestCase):
    def _check_short_reads(self, amount):
        payload = b'0123456789'
        source = ShortReader(payload + b'next-part')
        adapter = SizedFileAdapter(source, len(payload))
        chunks = []
        while True:
            chunk = adapter.read(amount)
            if not chunk:
                break
            chunks.append(chunk)
        self.assertEqual(b''.join(chunks), payload)
        self.assertEqual(adapter.offset, len(payload))
        self.assertEqual(source.tell(), len(payload))
        self.assertEqual(io.BytesIO.read(source), b'next-part')

    def test_short_reads_with_explicit_amount(self):
        self._check_short_reads(6)

    def test_short_reads_without_amount(self):
        self._check_short_reads(None)

    def test_short_reads_with_negative_amount(self):
        self._check_short_reads(-1)

    def test_offset_is_unchanged_when_read_fails(self):
        class FailingReader(io.BytesIO):
            def read(self, size=-1):
                raise IOError('read failed')

        adapter = SizedFileAdapter(FailingReader(b'0123456789'), 10)
        self.assertRaises(IOError, adapter.read, 4)
        self.assertEqual(adapter.offset, 0)

    def test_premature_eof_counts_only_returned_bytes(self):
        adapter = SizedFileAdapter(io.BytesIO(b'abc'), 10)
        self.assertEqual(adapter.read(6), b'abc')
        self.assertEqual(adapter.offset, 3)
        self.assertFalse(adapter.read(6))
        self.assertEqual(adapter.offset, 3)

    def test_zero_length_read_does_not_consume_data(self):
        source = io.BytesIO(b'0123456789')
        adapter = SizedFileAdapter(source, 4)
        self.assertEqual(adapter.read(0), b'')
        self.assertEqual(adapter.offset, 0)
        self.assertEqual(adapter.read(), b'0123')
        self.assertFalse(adapter.read())
        self.assertEqual(source.read(), b'456789')


if __name__ == '__main__':
    unittest.main()
