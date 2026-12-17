import unittest
from unittest.mock import Mock, patch, call

import reader


class Shutdown(unittest.TestCase):
    def test_server_waits_for_native_workers(self):
        self.assertFalse(reader.LocalServer.daemon_threads)
        self.assertTrue(reader.LocalServer.block_on_close)

    def run_browser(self, status, page_events, stale=False):
        browser=Mock()
        server=Mock(host='127.0.0.1:48623')
        order=Mock()
        order.attach_mock(server,'server')
        order.attach_mock(browser,'browser')
        browser.poll.return_value=status
        browser.wait.return_value=status or 0
        event=Mock()
        event.wait.side_effect=page_events
        event.is_set.return_value=True
        with (patch.object(reader,'make_server',return_value=server),
              patch.object(reader.subprocess,'Popen',return_value=browser),
              patch.object(reader,'last',reader.time.monotonic() - (101 if stale else 0)),
              patch.object(reader,'closed',event),
              patch.object(reader.time,'sleep')):
            result=reader.main()
        self.assertEqual(order.mock_calls[-3:],
                         [call.server.shutdown(),call.server.server_close(),call.browser.wait()])
        return result,event.wait.call_count

    def test_close_while_browser_alive(self):
        self.assertEqual(self.run_browser(None,[True]),(0,1))

    def test_forwarded_window_survives_launcher_exit(self):
        self.assertEqual(self.run_browser(0,[False,False,True]),(0,3))

    def test_missing_heartbeat_while_browser_alive(self):
        self.assertEqual(self.run_browser(None,[False,True],True),(0,2))

    def test_abandoned_forwarded_window(self):
        self.assertEqual(self.run_browser(0,[],True),(0,0))

    def test_crash_returns_failure(self):
        self.assertEqual(self.run_browser(-5,[]),(133,0))
