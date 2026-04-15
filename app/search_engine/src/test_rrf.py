
import unittest
from unittest.mock import MagicMock, patch
from engine import EngineManager

class TestRRF(unittest.TestCase):
    @patch('engine.psycopg.connect')
    @patch('engine.requests.post')
    @patch('engine.requests.get')
    def test_search_hybrid_rrf(self, mock_get, mock_post, mock_connect):
        # Mock DB connection and cursor
        mock_conn = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_cur = mock_conn.cursor.return_value.__enter__.return_value
        
        # Mock search_vector results (two chunks for hash1, one for hash2)
        # rows: file_hash, start_byte, end_byte, distance
        mock_cur.fetchall.return_value = [
            ('hash1', 0, 100, 0.1),
            ('hash2', 0, 100, 0.2),
            ('hash1', 101, 200, 0.3),
        ]
        
        # Mock FTS docs fetch
        mock_post_resp = MagicMock()
        mock_post_resp.status_code = 200
        mock_post_resp.json.return_value = {"docs": {"hash1": "text1", "hash2": "text2"}}
        mock_post.return_value = mock_post_resp
        
        # Mock search_fts results
        mock_get_resp = MagicMock()
        mock_get_resp.status_code = 200
        # hash2 is rank 1 in FTS, hash1 is rank 2
        mock_get_resp.json.return_value = [
            {"file_hash": "hash2", "score": 10.0, "snippet": "snippet_fts2", "start_byte": 0, "end_byte": 10},
            {"file_hash": "hash1", "score": 5.0, "snippet": "snippet_fts1", "start_byte": 0, "end_byte": 10},
        ]
        mock_get.return_value = mock_get_resp
        
        manager = EngineManager()
        
        # In Vector: hash1 is rank 1, hash2 is rank 2
        # In FTS: hash2 is rank 1, hash1 is rank 2
        # K = 60
        # hash1 score = 1/(60+1) + 1/(60+2) = 1/61 + 1/62
        # hash2 score = 1/(60+2) + 1/(60+1) = 1/62 + 1/61
        # They should have same score.
        
        results = manager.search_hybrid([0.1]*512, "query", limit=10)
        
        self.assertEqual(len(results), 2)
        self.assertAlmostEqual(results[0]['score'], 1/61 + 1/62)
        
        # Check metadata selection
        # For hash1: rrf_vec = 1/61, rrf_fts = 1/62. vec wins.
        # For hash2: rrf_vec = 1/62, rrf_fts = 1/61. fts wins.
        
        res_hash1 = next(r for r in results if r['file_hash'] == 'hash1')
        res_hash2 = next(r for r in results if r['file_hash'] == 'hash2')
        
        # hash1 snippet should come from vector (which uses snippet_margin)
        # hash2 snippet should come from fts
        self.assertEqual(res_hash2['snippet'], 'snippet_fts2')
        # Vector snippet for hash1 at 0-100 with margin 20: ...text1... (actually "text1" is short)
        self.assertTrue('text1' in res_hash1['snippet'])

if __name__ == '__main__':
    unittest.main()
