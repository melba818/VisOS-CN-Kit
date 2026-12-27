import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from backend.video_utils import VideoFrameExtractor
from scripts.prelabel_fourway import as_obb, proposals, restore
from scripts.visos_pipeline import main as pipeline_main


class FramesTests(unittest.TestCase):
    def test_four_views_non_square(self):
        for r, b in enumerate([(2, 3, 10, 7), (3, 10, 7, 18),
                               (10, 5, 18, 9), (5, 2, 9, 10)]):
            self.assertEqual(restore(b, r, 20, 12), (2, 3, 10, 7))

    def test_dedup_one_class_and_obb(self):
        views = [(2, 3, 10, 7), (3, 10, 7, 18), (10, 5, 18, 9), (5, 2, 9, 10)]
        model = Mock()
        predictions = []
        for i, box in enumerate(views):
            m = Mock()
            m.boxes.data.tolist.return_value = [[*box, i*.1+.5, 18], [0, 0, 2, 2, 1, 14]]
            predictions.append([m])
        model.side_effect = predictions
        hits = proposals(model, np.zeros((12,20,3)), 18, 640, .25, 'cpu')
        self.assertEqual(hits, [(2, 3, 10, 7, .8)])
        self.assertEqual(as_obb(hits[0], 20, 12, 'sheep')['points'],
                         [.1, .25, .5, .25, .5, 7/12, .1, 7/12])

    def test_sampling(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'source.avi'
            writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*'MJPG'), 10, (64,48))
            self.assertTrue(writer.isOpened())
            for i in range(11):
                writer.write(np.full((48,64,3),i*12,dtype=np.uint8))
            writer.release()
            for uniform, count, expected in [(True,3,[0,5,10]), (False,3,[0,2,4]), (True,20,list(range(11)))]:
                r = VideoFrameExtractor().extract_frames(source, Path(tmp), nth_frame=2,
                                                         max_frames=count, uniform=uniform)
                self.assertEqual([f['frame_number'] for f in r['frames']], expected)
                self.assertEqual(r['video_info']['width'],64)

    def test_wrong_training_route_rejected_before_writing(self):
        with patch('sys.argv',['visos_pipeline.py','train','--dataset','test','--arch','yolo26n-obb']), \
                patch('scripts.visos_pipeline.http_json') as http, self.assertRaises(SystemExit):
            pipeline_main()
        http.assert_not_called()

