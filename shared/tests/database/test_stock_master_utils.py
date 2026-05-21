"""
Tests for StockMasterDownloader -- KOSPI / KOSDAQ master data parsing.

Uses synthetic fixture files (in-memory) to verify the fixed-width parsers
produce correct columns and merge Part 1 + Part 2 without any fields dropped.
"""
import pytest
from pathlib import Path
from tempfile import TemporaryDirectory

from shared.database.stock_master_utils import StockMasterDownloader


# -- KOSDAQ Part 2 field spec (222 bytes total) ----------------
_KOSDAQ_FIELD_SPECS = [
    2, 1, 4, 4, 4, 1, 1, 1, 1, 1,
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1, 1, 1, 1, 1, 1, 9, 5, 5, 1,
    1, 1, 2, 1, 1, 1, 2, 2, 2, 3,
    1, 3, 12, 12, 8, 15, 21, 2, 7, 1,
    1, 1, 1, 1, 9, 9, 9, 5, 9, 8,
    9, 3, 1, 1, 1,
]

# -- KOSPI Part 2 field spec (228 bytes total) -----------------
_KOSPI_FIELD_SPECS = [
    2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1, 1, 1, 2, 1, 1,
    1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 1,
    9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1,
]


class TestFieldSpecIntegrity:
    """Verify field spec widths sum to expected record lengths."""

    def test_kosdaq_field_spec_sums_to_222(self):
        assert sum(_KOSDAQ_FIELD_SPECS) == 222

    def test_kospi_field_spec_sums_to_227(self):
        """KOSPI parser uses 227-byte field specs (228-1 for newline legacy)."""
        assert sum(_KOSPI_FIELD_SPECS) == 227

    def test_kosdaq_field_count_matches_columns(self):
        """65 field widths must map to 65 column names."""
        assert len(_KOSDAQ_FIELD_SPECS) == 65

    def test_kospi_field_count_matches_columns(self):
        """70 field widths must map to 70 column names."""
        assert len(_KOSPI_FIELD_SPECS) == 70


def _build_kosdaq_record(code: str, name: str, part2_values: dict, standard_code: str = "") -> str:
    """Build a single KOSDAQ .mst line (cp949-encodable) for tests.

    Part 1 = code(9) + standard_code(12) + name(variable)
    Part 2 = 222-byte fixed-width payload
    """
    if not standard_code:
        standard_code = f"KR7{code.ljust(6, '0')}001"
    # Build Part 2 as a 222-byte string using field specs
    part2_chars = []
    # We fill all fields with zeros/spaces, then overwrite specific fields.
    total = 222
    for width in _KOSDAQ_FIELD_SPECS:
        part2_chars.append("0" * width)
    raw_part2 = "".join(part2_chars)

    # Overwrite specific positions:
    # 기준가 starts after first 26 fields
    # Let's compute offsets
    offsets = []
    pos = 0
    for w in _KOSDAQ_FIELD_SPECS:
        offsets.append(pos)
        pos += w

    # Overwrite with part2_values (indexed by column name)
    _PART2_NAMES = [
        '증권그룹구분코드', '시가총액규모구분코드',
        '지수업종대분류코드', '지수업종중분류코드', '지수업종소분류코드',
        '벤처기업여부', '저유동성종목여부', '지배구조지수종목여부',
        'KRX섹터지수자동차', 'KRX섹터지수반도체',
        'KRX섹터지수바이오', 'KRX섹터지수금융', 'KRX섹터지수IT',
        'KRX섹터지수에너지화학', 'KRX섹터지수철강소재',
        'SPAC여부', 'KRX섹터지수미디어통신', 'KRX섹터지수건설',
        'Non1', 'KRX섹터지수증권',
        'KRX섹터지수선박', 'KRX섹터지수보험', 'KRX섹터지수운송',
        'SRI종목여부', '정리매매여부', '투자주의환기종목여부',
        '기준가', '매매수량단위', '시간외수량단위',
        '거래정지여부', '정리매매여부2', '관리종목여부',
        '시장경고코드', '시장경고예고여부', '불성실공시여부',
        '우회상장여부', '락구분코드', '액면변경구분코드',
        '증자구분코드', '증거금비율', '신용가능여부',
        '신용기간', '전일거래량', '액면가', '상장일자',
        '상장주수', '자본금', '결산월', '공모가',
        '우선주여부', '공매도과열종목여부', '이상급등종목여부',
        'KRX300종목여부', 'KOSDAQ150여부',
        '매출액', '영업이익', '경상이익', '당기순이익',
        'ROE', '기준년월', '시가총액', '그룹사코드',
        '회사신용한도초과여부', '담보대출가능여부', '대주가능여부',
    ]

    chars = list(raw_part2)
    for col_name, val in part2_values.items():
        idx = _PART2_NAMES.index(col_name)
        off = offsets[idx]
        w = _KOSDAQ_FIELD_SPECS[idx]
        val_str = str(val).rjust(w)[:w]
        for i, ch in enumerate(val_str):
            chars[off + i] = ch
    part2_str = "".join(chars)

    code_padded = code.ljust(9)
    std_padded = standard_code.ljust(12)
    return f"{code_padded}{std_padded}{name}{part2_str}\n"


class TestKosdaqMstParsing:
    """Verify _parse_kosdaq_mst returns all Part 2 columns."""

    def test_kosdaq_parser_returns_all_columns(self, tmp_path):
        """After parsing, the DataFrame should have Part 1 + Part 2 columns."""
        record = _build_kosdaq_record(
            code="247540",
            name="에코프로비엠",
            part2_values={
                "시가총액규모구분코드": "1",
                "지수업종대분류코드": "2500",
                "기준가": "000129500",
                "거래정지여부": "0",
                "관리종목여부": "0",
                "상장일자": "20180424",
                "시가총액": "015800000",
            },
        )

        mst_file = tmp_path / "kosdaq_code.mst"
        mst_file.write_text(record, encoding="cp949")

        dl = StockMasterDownloader(base_dir=tmp_path)
        df = dl._parse_kosdaq_mst(mst_file)

        # Part 1 columns
        assert "단축코드" in df.columns
        assert "표준코드" in df.columns
        assert "한글명" in df.columns

        # Part 2 columns (a representative sample)
        assert "시가총액규모구분코드" in df.columns
        assert "지수업종대분류코드" in df.columns
        assert "기준가" in df.columns
        assert "거래정지여부" in df.columns
        assert "관리종목여부" in df.columns
        assert "상장일자" in df.columns
        assert "시가총액" in df.columns
        assert "ROE" in df.columns
        assert "매출액" in df.columns
        assert "증거금비율" in df.columns
        assert "KOSDAQ150여부" in df.columns
        assert "대주가능여부" in df.columns

    def test_kosdaq_parser_total_column_count(self, tmp_path):
        """KOSDAQ should have 3 (Part1) + 65 (Part2) = 68 columns."""
        record = _build_kosdaq_record("247540", "에코프로비엠", {})
        mst_file = tmp_path / "kosdaq_code.mst"
        mst_file.write_text(record, encoding="cp949")

        dl = StockMasterDownloader(base_dir=tmp_path)
        df = dl._parse_kosdaq_mst(mst_file)

        assert len(df.columns) == 68, f"Expected 68 columns, got {len(df.columns)}"

    def test_kosdaq_parser_extracts_values(self, tmp_path):
        """Parser should extract specific Part 2 values correctly."""
        record = _build_kosdaq_record(
            code="247540",
            name="에코프로비엠",
            part2_values={
                "상장일자": "20180424",
            },
        )
        mst_file = tmp_path / "kosdaq_code.mst"
        mst_file.write_text(record, encoding="cp949")

        dl = StockMasterDownloader(base_dir=tmp_path)
        df = dl._parse_kosdaq_mst(mst_file)

        assert len(df) == 1
        row = df.iloc[0]
        assert "247540" in str(row["단축코드"])
        assert row["상장일자"] == 20180424

    def test_kosdaq_parser_multiple_records(self, tmp_path):
        """Parser should handle multiple records."""
        records = (
            _build_kosdaq_record("247540", "에코프로비엠", {"상장일자": "20180424"})
            + _build_kosdaq_record("086520", "에코프로", {"상장일자": "20160125"})
            + _build_kosdaq_record("373220", "LG에너지솔루션", {"상장일자": "20220127"})
        )
        mst_file = tmp_path / "kosdaq_code.mst"
        mst_file.write_text(records, encoding="cp949")

        dl = StockMasterDownloader(base_dir=tmp_path)
        df = dl._parse_kosdaq_mst(mst_file)

        assert len(df) == 3
        assert len(df.columns) == 68


class TestKospiMstParsing:
    """Verify _parse_kospi_mst (already working -- sanity check)."""

    def _build_kospi_record(self, code, std_code, name):
        """Build a single KOSPI .mst line."""
        code_padded = code.ljust(9)
        std_padded = std_code.ljust(12)
        part2_str = "0" * 228
        return f"{code_padded}{std_padded}{name}{part2_str}\n"

    def test_kospi_parser_returns_all_columns(self, tmp_path):
        record = self._build_kospi_record("005930", "KR7005930003", "삼성전자")
        mst_file = tmp_path / "kospi_code.mst"
        mst_file.write_text(record, encoding="cp949")

        dl = StockMasterDownloader(base_dir=tmp_path)
        df = dl._parse_kospi_mst(mst_file)

        # Part 1
        assert "단축코드" in df.columns
        assert "표준코드" in df.columns
        assert "한글명" in df.columns
        # Part 2
        assert "시가총액" in df.columns
        assert "ROE" in df.columns
        assert len(df.columns) == 73  # 3 (Part1) + 70 (Part2)
