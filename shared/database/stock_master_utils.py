"""
Stock Master Data Utilities
Modernized from open-trading-api-main/stocks_info/

Provides utilities for downloading and parsing Korean stock market master data files.
Supports KOSPI, KOSDAQ, KONEX, and other market segments.

Original source: KIS Open Trading API examples
Migration date: 2026-02-09
"""

import os
import ssl
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional, Dict, Any
import pandas as pd
from io import StringIO

from shared.core.logger import get_logger

logger = get_logger(__name__)


class StockMasterDownloader:
    """
    Downloads and parses stock master data files from Korean exchanges.
    
    Supports multiple market segments:
    - KOSPI (Korea Stock Exchange)
    - KOSDAQ (Korean Securities Dealers Automated Quotations)
    - KONEX (Korea New Exchange)
    - Member codes (Securities firms)
    - Sector and theme classifications
    """
    
    BASE_URL = "https://new.real.download.dws.co.kr/common/master"
    
    def __init__(self, base_dir: Optional[Path] = None):
        """
        Initialize downloader.
        
        Args:
            base_dir: Directory to store downloaded files (default: current directory)
        """
        self.base_dir = base_dir or Path.cwd()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        # Scoped SSL context for corporate proxies (does NOT mutate global state)
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE
        
        logger.info(f"StockMasterDownloader initialized", base_dir=str(self.base_dir))
    
    def download_file(self, filename: str) -> Path:
        """
        Download a master data file.
        
        Args:
            filename: Name of the file to download
            
        Returns:
            Path to downloaded file
        """
        url = f"{self.BASE_URL}/{filename}"
        output_path = self.base_dir / filename
        
        logger.info(f"Downloading {filename}...", url=url)
        
        try:
            with urllib.request.urlopen(url, context=self._ssl_ctx) as resp:
                output_path.write_bytes(resp.read())
            logger.info(f"Downloaded {filename}", size_bytes=output_path.stat().st_size)
            return output_path
        except Exception as e:
            logger.error(f"Failed to download {filename}", error=str(e))
            raise
    
    def extract_zip(self, zip_path: Path) -> Path:
        """
        Extract a zip file.
        
        Args:
            zip_path: Path to zip file
            
        Returns:
            Path to extracted directory
        """
        extract_dir = zip_path.parent
        
        logger.info(f"Extracting {zip_path.name}...")
        
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_dir)
        
        # Clean up zip file
        zip_path.unlink()
        
        logger.info(f"Extracted {zip_path.name}")
        return extract_dir
    
    def get_kospi_master(self, verbose: bool = False) -> pd.DataFrame:
        """
        Download and parse KOSPI stock master data.
        
        Args:
            verbose: Enable verbose logging
            
        Returns:
            DataFrame with KOSPI stock information
        """
        logger.info("Fetching KOSPI master data...")
        
        # Download and extract
        zip_path = self.download_file("kospi_code.mst.zip")
        self.extract_zip(zip_path)
        
        # Parse master file
        mst_path = self.base_dir / "kospi_code.mst"
        df = self._parse_kospi_mst(mst_path)
        
        # Cleanup
        mst_path.unlink()
        
        logger.info(f"KOSPI master data loaded", records=len(df))
        return df
    
    def _parse_kospi_mst(self, file_path: Path) -> pd.DataFrame:
        """
        Parse KOSPI master data file.
        
        Format:
        - Part 1 (first 30 chars): Code, Standard code, Korean name
        - Part 2 (last 228 chars): Various market indicators and financial data
        """
        tmp_fil1 = file_path.parent / "kospi_code_part1.tmp"
        tmp_fil2 = file_path.parent / "kospi_code_part2.tmp"
        
        # Split file into two parts
        with open(file_path, mode="r", encoding="cp949") as f, \
             open(tmp_fil1, mode="w", encoding="utf-8") as wf1, \
             open(tmp_fil2, mode="w", encoding="utf-8") as wf2:
            
            for row in f:
                # Part 1: Basic info
                rf1 = row[0:len(row) - 228]
                code = rf1[0:9].rstrip()
                standard_code = rf1[9:21].rstrip()
                name = rf1[21:].strip()
                wf1.write(f"{code},{standard_code},{name}\n")
                
                # Part 2: Extended info
                rf2 = row[-228:]
                wf2.write(rf2)
        
        # Parse part 1
        part1_columns = ['단축코드', '표준코드', '한글명']
        df1 = pd.read_csv(tmp_fil1, header=None, names=part1_columns)
        
        # Parse part 2 (fixed-width format)
        field_specs = [
            2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
            1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1, 1, 1, 2, 1, 1,
            1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 1,
            9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1
        ]
        
        part2_columns = [
            '그룹코드', '시가총액규모', '지수업종대분류', '지수업종중분류', '지수업종소분류',
            '제조업', '저유동성', '지배구조지수종목', 'KOSPI200섹터업종', 'KOSPI100',
            'KOSPI50', 'KRX', 'ETP', 'ELW발행', 'KRX100',
            'KRX자동차', 'KRX반도체', 'KRX바이오', 'KRX은행', 'SPAC',
            'KRX에너지화학', 'KRX철강', '단기과열', 'KRX미디어통신', 'KRX건설',
            'Non1', 'KRX증권', 'KRX선박', 'KRX섹터_보험', 'KRX섹터_운송',
            'SRI', '기준가', '매매수량단위', '시간외수량단위', '거래정지',
            '정리매매', '관리종목', '시장경고', '경고예고', '불성실공시',
            '우회상장', '락구분', '액면변경', '증자구분', '증거금비율',
            '신용가능', '신용기간', '전일거래량', '액면가', '상장일자',
            '상장주수', '자본금', '결산월', '공모가', '우선주',
            '공매도과열', '이상급등', 'KRX300', 'KOSPI', '매출액',
            '영업이익', '경상이익', '당기순이익', 'ROE', '기준년월',
            '시가총액', '그룹사코드', '회사신용한도초과', '담보대출가능', '대주가능'
        ]
        
        df2 = pd.read_fwf(tmp_fil2, widths=field_specs, names=part2_columns)
        
        # Merge parts
        df = pd.merge(df1, df2, how='outer', left_index=True, right_index=True)
        
        # Cleanup temp files
        tmp_fil1.unlink()
        tmp_fil2.unlink()
        
        return df
    
    def get_kosdaq_master(self) -> pd.DataFrame:
        """
        Download and parse KOSDAQ stock master data.
        
        Returns:
            DataFrame with KOSDAQ stock information
        """
        logger.info("Fetching KOSDAQ master data...")
        
        zip_path = self.download_file("kosdaq_code.mst.zip")
        self.extract_zip(zip_path)
        
        mst_path = self.base_dir / "kosdaq_code.mst"
        df = self._parse_kosdaq_mst(mst_path)
        
        mst_path.unlink()
        
        logger.info(f"KOSDAQ master data loaded", records=len(df))
        return df
    
    def _parse_kosdaq_mst(self, file_path: Path) -> pd.DataFrame:
        """
        Parse KOSDAQ master data file.

        Format:
        - Part 1 (first N chars): 단축코드(9), 표준코드(12), 한글명(variable)
        - Part 2 (last 222 chars): Market indicators and financial data

        The Part 2 layout is the KOSDAQ-specific 222-byte fixed-width
        record identical to the KIS Open Trading API specification.
        """
        tmp_fil1 = file_path.parent / "kosdaq_code_part1.tmp"
        tmp_fil2 = file_path.parent / "kosdaq_code_part2.tmp"

        with open(file_path, mode="r", encoding="cp949") as f, \
             open(tmp_fil1, mode="w", encoding="utf-8") as wf1, \
             open(tmp_fil2, mode="w", encoding="utf-8") as wf2:

            for row in f:
                row = row.rstrip('\n\r')
                rf1 = row[0:len(row) - 222]
                code = rf1[0:9].rstrip()
                standard_code = rf1[9:21].rstrip()
                name = rf1[21:].strip()
                wf1.write(f"{code},{standard_code},{name}\n")

                rf2 = row[-222:]
                wf2.write(rf2 + '\n')

        part1_columns = ['단축코드', '표준코드', '한글명']
        df1 = pd.read_csv(tmp_fil1, header=None, names=part1_columns)

        # -- Part 2: 222-byte KOSDAQ fixed-width record --------------
        field_specs = [
            2, 1, 4, 4, 4, 1, 1, 1, 1, 1,
            1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
            1, 1, 1, 1, 1, 1, 9, 5, 5, 1,
            1, 1, 2, 1, 1, 1, 2, 2, 2, 3,
            1, 3, 12, 12, 8, 15, 21, 2, 7, 1,
            1, 1, 1, 1, 9, 9, 9, 5, 9, 8,
            9, 3, 1, 1, 1,
        ]

        part2_columns = [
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

        df2 = pd.read_fwf(tmp_fil2, widths=field_specs, names=part2_columns)

        # Merge parts by index
        df = pd.merge(df1, df2, how='outer', left_index=True, right_index=True)

        # Cleanup temp files
        tmp_fil1.unlink()
        tmp_fil2.unlink()

        return df
    
    def get_member_codes(self) -> pd.DataFrame:
        """
        Download and parse member (securities firm) codes.
        
        Returns:
            DataFrame with member company information
        """
        logger.info("Fetching member codes...")
        
        file_path = self.download_file("memcode.mst")
        
        with open(file_path, mode="r", encoding="cp949") as f:
            lines = f.readlines()
        
        data = []
        for row in lines:
            if row.strip():
                code = row[:5].strip()
                name = row[5:-2].strip()
                country_flag = row[-2:].strip()
                data.append([code, name, country_flag])
        
        columns = ['회원사코드', '회원사명', '구분(0=국내, 1=외국)']
        df = pd.DataFrame(data, columns=columns)
        
        file_path.unlink()
        
        logger.info(f"Member codes loaded", records=len(df))
        return df


def get_stock_master(market: str = "kospi", base_dir: Optional[Path] = None) -> pd.DataFrame:
    """
    Convenience function to get stock master data.
    
    Args:
        market: Market segment ("kospi", "kosdaq", "member")
        base_dir: Directory to store files
        
    Returns:
        DataFrame with stock master data
        
    Example:
        >>> df = get_stock_master("kospi")
        >>> print(df[['단축코드', '한글명', '시가총액']])
    """
    downloader = StockMasterDownloader(base_dir)
    
    market = market.lower()
    if market == "kospi":
        return downloader.get_kospi_master()
    elif market == "kosdaq":
        return downloader.get_kosdaq_master()
    elif market == "member":
        return downloader.get_member_codes()
    else:
        raise ValueError(f"Unknown market: {market}. Use 'kospi', 'kosdaq', or 'member'")


__all__ = [
    "StockMasterDownloader",
    "get_stock_master",
]
