"""
User-Agent Randomization

User-Agent 헤더 자동 생성 및 랜덤화

기능:
- 실제 브라우저 User-Agent 목록
- 랜덤 선택
- OS/브라우저 조합
- 버전 업데이트
"""

import random
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from enum import Enum
from shared.core.logger import get_logger

logger = get_logger(__name__)


class BrowserType(Enum):
    """브라우저 유형"""
    CHROME = "chrome"
    FIREFOX = "firefox"
    SAFARI = "safari"
    EDGE = "edge"
    OPERA = "opera"


class OSType(Enum):
    """운영체제 유형"""
    WINDOWS = "windows"
    MACOS = "macos"
    LINUX = "linux"
    IOS = "ios"
    ANDROID = "android"


@dataclass
class UserAgentTemplate:
    """User-Agent 템플릿"""
    browser: BrowserType
    os: OSType
    template: str
    
    def generate(self, version: Optional[str] = None) -> str:
        """
        User-Agent 생성
        
        Args:
            version: 브라우저 버전 (None이면 기본값 사용)
        
        Returns:
            User-Agent 문자열
        """
        if version:
            return self.template.format(version=version)
        return self.template


class UserAgentGenerator:
    """User-Agent 생성기"""
    
    # 실제 User-Agent 템플릿
    TEMPLATES: List[UserAgentTemplate] = [
        # Chrome (Windows)
        UserAgentTemplate(
            browser=BrowserType.CHROME,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ),
        UserAgentTemplate(
            browser=BrowserType.CHROME,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        ),
        
        # Chrome (macOS)
        UserAgentTemplate(
            browser=BrowserType.CHROME,
            os=OSType.MACOS,
            template="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ),
        
        # Chrome (Linux)
        UserAgentTemplate(
            browser=BrowserType.CHROME,
            os=OSType.LINUX,
            template="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ),
        
        # Firefox (Windows)
        UserAgentTemplate(
            browser=BrowserType.FIREFOX,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        ),
        UserAgentTemplate(
            browser=BrowserType.FIREFOX,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
        ),
        
        # Firefox (macOS)
        UserAgentTemplate(
            browser=BrowserType.FIREFOX,
            os=OSType.MACOS,
            template="Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0",
        ),
        
        # Safari (macOS)
        UserAgentTemplate(
            browser=BrowserType.SAFARI,
            os=OSType.MACOS,
            template="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        ),
        UserAgentTemplate(
            browser=BrowserType.SAFARI,
            os=OSType.MACOS,
            template="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
        ),
        
        # Safari (iOS)
        UserAgentTemplate(
            browser=BrowserType.SAFARI,
            os=OSType.IOS,
            template="Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
        ),
        
        # Edge (Windows)
        UserAgentTemplate(
            browser=BrowserType.EDGE,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
        ),
        
        # Opera (Windows)
        UserAgentTemplate(
            browser=BrowserType.OPERA,
            os=OSType.WINDOWS,
            template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 OPR/106.0.0.0",
        ),
        
        # Chrome (Android)
        UserAgentTemplate(
            browser=BrowserType.CHROME,
            os=OSType.ANDROID,
            template="Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.144 Mobile Safari/537.36",
        ),
    ]
    
    def __init__(self):
        """초기화"""
        # 통계
        self.total_generated = 0
        self.by_browser: Dict[BrowserType, int] = {}
        self.by_os: Dict[OSType, int] = {}
    
    def generate_random(self) -> str:
        """
        랜덤 User-Agent 생성
        
        Returns:
            User-Agent 문자열
        """
        template = random.choice(self.TEMPLATES)
        user_agent = template.generate()
        
        # 통계
        self.total_generated += 1
        self.by_browser[template.browser] = self.by_browser.get(template.browser, 0) + 1
        self.by_os[template.os] = self.by_os.get(template.os, 0) + 1
        
        logger.debug(f"Generated User-Agent: {template.browser.value}/{template.os.value}")
        
        return user_agent
    
    def generate_by_browser(self, browser: BrowserType) -> str:
        """
        특정 브라우저 User-Agent 생성
        
        Args:
            browser: 브라우저 유형
        
        Returns:
            User-Agent 문자열
        """
        templates = [t for t in self.TEMPLATES if t.browser == browser]
        
        if not templates:
            logger.warning(f"No templates for browser: {browser}")
            return self.generate_random()
        
        template = random.choice(templates)
        user_agent = template.generate()
        
        # 통계
        self.total_generated += 1
        self.by_browser[template.browser] = self.by_browser.get(template.browser, 0) + 1
        self.by_os[template.os] = self.by_os.get(template.os, 0) + 1
        
        return user_agent
    
    def generate_by_os(self, os: OSType) -> str:
        """
        특정 OS User-Agent 생성
        
        Args:
            os: 운영체제 유형
        
        Returns:
            User-Agent 문자열
        """
        templates = [t for t in self.TEMPLATES if t.os == os]
        
        if not templates:
            logger.warning(f"No templates for OS: {os}")
            return self.generate_random()
        
        template = random.choice(templates)
        user_agent = template.generate()
        
        # 통계
        self.total_generated += 1
        self.by_browser[template.browser] = self.by_browser.get(template.browser, 0) + 1
        self.by_os[template.os] = self.by_os.get(template.os, 0) + 1
        
        return user_agent
    
    def generate_by_browser_and_os(self, browser: BrowserType, os: OSType) -> str:
        """
        특정 브라우저/OS 조합 User-Agent 생성
        
        Args:
            browser: 브라우저 유형
            os: 운영체제 유형
        
        Returns:
            User-Agent 문자열
        """
        templates = [
            t for t in self.TEMPLATES
            if t.browser == browser and t.os == os
        ]
        
        if not templates:
            logger.warning(f"No templates for {browser}/{os}")
            return self.generate_random()
        
        template = random.choice(templates)
        user_agent = template.generate()
        
        # 통계
        self.total_generated += 1
        self.by_browser[template.browser] = self.by_browser.get(template.browser, 0) + 1
        self.by_os[template.os] = self.by_os.get(template.os, 0) + 1
        
        return user_agent
    
    def get_statistics(self) -> Dict[str, Any]:
        """통계"""
        return {
            "total_generated": self.total_generated,
            "by_browser": {k.value: v for k, v in self.by_browser.items()},
            "by_os": {k.value: v for k, v in self.by_os.items()},
        }


class UserAgentRotator:
    """User-Agent 회전기"""
    
    def __init__(self, generator: Optional[UserAgentGenerator] = None):
        """
        Args:
            generator: User-Agent 생성기
        """
        self.generator = generator or UserAgentGenerator()
        
        # 현재 User-Agent
        self.current_user_agent: Optional[str] = None
        
        # 회전 카운터
        self.rotation_count = 0
    
    def get_user_agent(self, rotate_every: int = 1) -> str:
        """
        User-Agent 가져오기
        
        Args:
            rotate_every: N번마다 회전 (1이면 매번 회전)
        
        Returns:
            User-Agent 문자열
        """
        if self.current_user_agent is None or self.rotation_count % rotate_every == 0:
            self.current_user_agent = self.generator.generate_random()
            logger.debug(f"Rotated User-Agent (count: {self.rotation_count})")
        
        self.rotation_count += 1
        
        return self.current_user_agent
    
    def force_rotate(self) -> str:
        """
        강제 회전
        
        Returns:
            새로운 User-Agent 문자열
        """
        self.current_user_agent = self.generator.generate_random()
        self.rotation_count += 1
        
        logger.debug("Forced User-Agent rotation")
        
        return self.current_user_agent
    
    def get_headers(self, rotate_every: int = 1) -> Dict[str, str]:
        """
        User-Agent 포함 헤더 생성
        
        Args:
            rotate_every: N번마다 회전
        
        Returns:
            헤더 딕셔너리
        """
        user_agent = self.get_user_agent(rotate_every)
        
        return {
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }


def create_user_agent_generator() -> UserAgentGenerator:
    """
    User-Agent 생성기 생성 (팩토리 함수)
    
    Returns:
        UserAgentGenerator
    """
    return UserAgentGenerator()


def create_user_agent_rotator(
    generator: Optional[UserAgentGenerator] = None,
) -> UserAgentRotator:
    """
    User-Agent 회전기 생성 (팩토리 함수)
    
    Args:
        generator: User-Agent 생성기
    
    Returns:
        UserAgentRotator
    """
    return UserAgentRotator(generator=generator)


# 전역 싱글톤
_global_generator: Optional[UserAgentGenerator] = None
_global_rotator: Optional[UserAgentRotator] = None


def get_random_user_agent() -> str:
    """
    글로벌 싱글톤에서 랜덤 User-Agent 가져오기
    
    Returns:
        User-Agent 문자열
    """
    global _global_generator
    
    if _global_generator is None:
        _global_generator = UserAgentGenerator()
    
    return _global_generator.generate_random()


def get_rotating_user_agent(rotate_every: int = 1) -> str:
    """
    글로벌 싱글톤에서 회전 User-Agent 가져오기
    
    Args:
        rotate_every: N번마다 회전
    
    Returns:
        User-Agent 문자열
    """
    global _global_rotator
    
    if _global_rotator is None:
        _global_rotator = UserAgentRotator()
    
    return _global_rotator.get_user_agent(rotate_every)
