"""Local API boundary checks without a database. No simulated SQL results."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app/backend"))
from fastapi.testclient import TestClient
from marketlab_api.main import create_app
from marketlab_api.sqlmap import SQL_MAP
from marketlab_api.importer import parse_csv
from marketlab_api.errors import ApiError, translate
import re

class Contract(unittest.TestCase):
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    def test_csv(self):
        header = b"Ticker,TradeDate,Open,High,Low,Close,Volume"
        row = b"DEMO01,2025-01-02,1,2,1,2,0"
        self.assertEqual(parse_csv(header+b"\n"+row,500,1), [(2,row.decode().split(","))])
        for data,code in [(header+b",Extra","CSV_HEADER"), (header+b"\n"+b'"oops',"CSV_SYNTAX"),
                          (header+b"\n"+b"x"*150000,"CSV_SYNTAX"), (header+b"\n1","CSV_COLUMNS")]:
            with self.assertRaises(ApiError) as err:
                parse_csv(data,200000,1)
            self.assertEqual(err.exception.code,code)
    def test_routes(self):
        norm = lambda path: re.sub(r"{[^}]+}", "{}", path)
        expected = {(e["method"],norm(e["path"])) for e in SQL_MAP}
        actual = {(m,norm(p)) for p,v in self.client.app.openapi()["paths"].items()
                  if p not in ("/v1/health","/v1/meta/sql-map") for m in map(str.upper,v)}
        self.assertEqual(actual,expected)
        self.assertEqual(self.client.get("/v1/meta/sql-map").json()["items"], SQL_MAP)
    def test_limits(self):
        for url in ("1/stocks?offset=2147483648","1/stocks?sort=SQL","0/calendar","2147483648/quality"):
            r = self.client.get("/v1/datasets/"+url)
            self.assertEqual((r.status_code,r.json()["code"],r.json()["request_id"]),
                             (422,"VALIDATION_ERROR",r.headers["X-Request-ID"]))
    def test_post(self):
        r = self.client.post("/v1/imports",headers={"Origin":"https://example.org"})
        self.assertEqual((r.status_code,r.json()["code"]),(403,"ORIGIN_DENIED"))
        r = self.client.post("/v1/imports", data={"dataset_id":3}, files={"file":("x.csv",b"bad")})
        self.assertEqual((r.status_code,r.json()["code"]),(422,"CSV_HEADER"))
    def test_errors(self):
        err = translate(Exception("[SQL Server]private (51052) (SQLExecDirectW)"))
        self.assertEqual((err.status,err.code),(409,"SQL_51052"))
        self.assertNotIn("private",err.detail)

if __name__ == "__main__":
    unittest.main()
