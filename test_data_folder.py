import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from edit_keypoints_app import app, KEYPOINTS_SUFFIX


class DataFolderFlowTests(unittest.TestCase):
    def test_open_save_and_resume_supported_layouts(self):
        client = app.test_client()
        for layout in ('flat', 'single', 'multiple'):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'dataset'
                run = 'dataset' if layout == 'single' else 'D0001B'
                base = source / run if layout == 'multiple' else source
                labels = base / ('label' if layout == 'flat' else 'keypoints_coco133')
                images = base / ('image' if layout == 'flat' else 'images')
                labels.mkdir(parents=True)
                images.mkdir()
                filename = run + '_0.jpg'
                json_name = run + '_0' + KEYPOINTS_SUFFIX
                original = {'keypoints_2d': [0] * 399}
                (labels / json_name).write_text(json.dumps(original), encoding='utf-8')
                Image.new('RGB', (8, 8)).save(images / filename)
                response = client.post('/api/open_data_folder', json={'data_dir': str(source)})
                self.assertEqual(response.status_code, 200)
                output = Path(response.json['output_dir'])
                self.assertEqual(output, Path(str(source) + '_labeled'))
                self.assertTrue((output / 'image').is_dir())
                self.assertTrue((output / 'label').is_dir())
                payload = {'json_parent': str(source), 'run': run, 'output_dir': str(output)}
                self.assertEqual(client.post('/api/runs_custom', json=payload).json['runs'], [run])
                self.assertEqual(client.post('/api/images_custom', json=payload).json['images'], [filename])
                with client.get('/api/image_custom/' + filename, query_string=payload) as image_response:
                    self.assertEqual(image_response.status_code, 200)
                edited = [1] * 399
                saved = client.post('/api/keypoints_custom/' + filename + '/save', json={**payload, 'keypoints_2d': edited})
                self.assertEqual(saved.status_code, 200)
                self.assertTrue((output / 'image' / filename).is_file())
                self.assertEqual(json.loads((labels / json_name).read_text())['keypoints_2d'], original['keypoints_2d'])
                self.assertEqual(client.post('/api/open_data_folder', json={'data_dir': str(source)}).status_code, 200)
                self.assertEqual(client.post('/api/keypoints_custom/' + filename, json=payload).json['keypoints_2d'], edited)

    def test_invalid_folder_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'empty'
            source.mkdir()
            response = app.test_client().post('/api/open_data_folder', json={'data_dir': str(source)})
            self.assertEqual(response.status_code, 400)
            self.assertFalse(Path(str(source) + '_labeled').exists())

    def test_flat_layout_separates_videos(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / 'label').mkdir()
            (source / 'image').mkdir()
            for run in ('D0001B', 'D0002B'):
                (source / 'label' / (run + '_0' + KEYPOINTS_SUFFIX)).write_text('{}')
                (source / 'image' / (run + '_0.jpg')).touch()
            response = app.test_client().post('/api/images_custom', json={'json_parent': tmp, 'run': 'D0001B'})
            self.assertEqual(response.json['images'], ['D0001B_0.jpg'])


if __name__ == '__main__':
    unittest.main()
