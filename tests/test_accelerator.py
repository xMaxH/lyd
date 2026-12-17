import unittest
from unittest.mock import Mock,patch
import speech


class DeviceSelection(unittest.TestCase):
    def setUp(self):
        speech.failures.clear()

    def tearDown(self):
        speech.failures.clear()

    def test_cpu_skips_gpu_probe(self):
        with patch.object(speech.accel,'detect') as probe:
            self.assertEqual(speech.device_info('vox','cpu')['active'],'cpu')
            probe.assert_not_called()

    def test_no_gpu_reports_reason(self):
        with patch.object(speech.accel,'detect',return_value=('','Unavailable')):
            for mode in ('auto','gpu'):
                info=speech.device_info('vox',mode)
                self.assertEqual(info['active'],'cpu')
                self.assertEqual(info['reason'],'Unavailable')

    def test_real_provider_required(self):
        session=Mock()
        session.get_providers.return_value=['CPUExecutionProvider']
        with self.assertRaises(RuntimeError):
            speech.accel.check(session,True)

    def test_gpu_error_retries_cpu_only_for_affected_model(self):
        with patch.object(speech.accel,'detect',return_value=('NVIDIA','')), \
             patch.object(speech,'_render',side_effect=[RuntimeError(),{'audio':'ok'}]) as synth:
            result=speech.render('Test','vox','auto')
            self.assertEqual([c.args[-1] for c in synth.call_args_list],[True,False])
            self.assertEqual(result['device']['active'],'cpu')
            self.assertEqual(speech.device_info('vox')['active'],'cpu')
            self.assertEqual(speech.device_info('ryan')['active'],'gpu')

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            speech.device_info('vox','invalid')
