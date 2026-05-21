"""
Tests for User-Agent Generator

User-Agent 생성기 테스트
"""

import pytest

from crawler.app.core.user_agent import (
    BrowserType,
    OSType,
    UserAgentTemplate,
    UserAgentGenerator,
    UserAgentRotator,
    create_user_agent_generator,
    create_user_agent_rotator,
    get_random_user_agent,
    get_rotating_user_agent,
)


# ============================================================================
# Test: BrowserType Enum
# ============================================================================

def test_browser_type_values():
    """브라우저 유형 값 확인"""
    assert BrowserType.CHROME.value == "chrome"
    assert BrowserType.FIREFOX.value == "firefox"
    assert BrowserType.SAFARI.value == "safari"
    assert BrowserType.EDGE.value == "edge"
    assert BrowserType.OPERA.value == "opera"


# ============================================================================
# Test: OSType Enum
# ============================================================================

def test_os_type_values():
    """운영체제 유형 값 확인"""
    assert OSType.WINDOWS.value == "windows"
    assert OSType.MACOS.value == "macos"
    assert OSType.LINUX.value == "linux"
    assert OSType.IOS.value == "ios"
    assert OSType.ANDROID.value == "android"


# ============================================================================
# Test: UserAgentTemplate
# ============================================================================

def test_user_agent_template_initialization():
    """User-Agent 템플릿 초기화"""
    template = UserAgentTemplate(
        browser=BrowserType.CHROME,
        os=OSType.WINDOWS,
        template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
    )
    
    assert template.browser == BrowserType.CHROME
    assert template.os == OSType.WINDOWS
    assert "Chrome/120.0.0.0" in template.template


def test_user_agent_template_generate():
    """User-Agent 생성"""
    template = UserAgentTemplate(
        browser=BrowserType.CHROME,
        os=OSType.WINDOWS,
        template="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/{version}",
    )
    
    # 버전 지정
    user_agent = template.generate(version="120.0.0.0")
    assert user_agent == "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"
    
    # 버전 미지정 (템플릿 그대로)
    user_agent = template.generate()
    assert "{version}" in user_agent


# ============================================================================
# Test: UserAgentGenerator
# ============================================================================

def test_user_agent_generator_initialization():
    """User-Agent 생성기 초기화"""
    generator = UserAgentGenerator()
    
    assert generator.total_generated == 0
    assert len(generator.TEMPLATES) > 0


def test_user_agent_generator_templates_exist():
    """템플릿 존재 확인"""
    generator = UserAgentGenerator()
    
    # 최소 10개 이상의 템플릿
    assert len(generator.TEMPLATES) >= 10
    
    # Chrome, Firefox, Safari 템플릿 존재
    browsers = {t.browser for t in generator.TEMPLATES}
    assert BrowserType.CHROME in browsers
    assert BrowserType.FIREFOX in browsers
    assert BrowserType.SAFARI in browsers


def test_user_agent_generator_generate_random():
    """랜덤 User-Agent 생성"""
    generator = UserAgentGenerator()
    
    user_agent = generator.generate_random()
    
    assert user_agent is not None
    assert len(user_agent) > 0
    assert "Mozilla" in user_agent
    
    # 통계 업데이트 확인
    assert generator.total_generated == 1


def test_user_agent_generator_generate_multiple():
    """여러 User-Agent 생성"""
    generator = UserAgentGenerator()
    
    user_agents = set()
    
    for _ in range(20):
        user_agent = generator.generate_random()
        user_agents.add(user_agent)
    
    # 20번 생성 시 최소 2개 이상 다른 User-Agent
    assert len(user_agents) >= 2
    
    # 통계
    assert generator.total_generated == 20


def test_user_agent_generator_generate_by_browser():
    """브라우저별 User-Agent 생성"""
    generator = UserAgentGenerator()
    
    # Chrome
    chrome_ua = generator.generate_by_browser(BrowserType.CHROME)
    assert "Chrome" in chrome_ua
    
    # Firefox
    firefox_ua = generator.generate_by_browser(BrowserType.FIREFOX)
    assert "Firefox" in firefox_ua
    
    # Safari
    safari_ua = generator.generate_by_browser(BrowserType.SAFARI)
    assert "Safari" in safari_ua


def test_user_agent_generator_generate_by_os():
    """OS별 User-Agent 생성"""
    generator = UserAgentGenerator()
    
    # Windows
    windows_ua = generator.generate_by_os(OSType.WINDOWS)
    assert "Windows" in windows_ua
    
    # macOS
    macos_ua = generator.generate_by_os(OSType.MACOS)
    assert "Macintosh" in macos_ua or "Mac OS X" in macos_ua
    
    # Linux
    linux_ua = generator.generate_by_os(OSType.LINUX)
    assert "Linux" in linux_ua


def test_user_agent_generator_generate_by_browser_and_os():
    """브라우저/OS 조합 User-Agent 생성"""
    generator = UserAgentGenerator()
    
    # Chrome + Windows
    chrome_windows = generator.generate_by_browser_and_os(
        BrowserType.CHROME,
        OSType.WINDOWS
    )
    assert "Chrome" in chrome_windows
    assert "Windows" in chrome_windows
    
    # Firefox + macOS
    firefox_macos = generator.generate_by_browser_and_os(
        BrowserType.FIREFOX,
        OSType.MACOS
    )
    assert "Firefox" in firefox_macos
    assert "Macintosh" in firefox_macos or "Mac OS X" in firefox_macos


def test_user_agent_generator_fallback():
    """존재하지 않는 조합 시 폴백"""
    generator = UserAgentGenerator()
    
    # 존재하지 않는 조합 (Opera + iOS 등)
    # 폴백으로 랜덤 생성
    user_agent = generator.generate_by_browser_and_os(
        BrowserType.OPERA,
        OSType.IOS
    )
    
    # 여전히 유효한 User-Agent 반환
    assert user_agent is not None
    assert "Mozilla" in user_agent


def test_user_agent_generator_statistics():
    """통계"""
    generator = UserAgentGenerator()
    
    # Chrome 5번
    for _ in range(5):
        generator.generate_by_browser(BrowserType.CHROME)
    
    # Firefox 3번
    for _ in range(3):
        generator.generate_by_browser(BrowserType.FIREFOX)
    
    stats = generator.get_statistics()
    
    assert stats["total_generated"] == 8
    assert stats["by_browser"]["chrome"] == 5
    assert stats["by_browser"]["firefox"] == 3


# ============================================================================
# Test: UserAgentRotator
# ============================================================================

def test_user_agent_rotator_initialization():
    """User-Agent 회전기 초기화"""
    rotator = UserAgentRotator()
    
    assert rotator.current_user_agent is None
    assert rotator.rotation_count == 0


def test_user_agent_rotator_get_user_agent():
    """User-Agent 가져오기"""
    rotator = UserAgentRotator()
    
    user_agent = rotator.get_user_agent()
    
    assert user_agent is not None
    assert rotator.current_user_agent == user_agent
    assert rotator.rotation_count == 1


def test_user_agent_rotator_rotate_every_time():
    """매번 회전 (rotate_every=1)"""
    rotator = UserAgentRotator()
    
    user_agents = []
    
    for _ in range(5):
        user_agent = rotator.get_user_agent(rotate_every=1)
        user_agents.append(user_agent)
    
    # 5번 호출 시 최소 2개 이상 다른 User-Agent
    assert len(set(user_agents)) >= 2


def test_user_agent_rotator_rotate_every_n():
    """N번마다 회전"""
    rotator = UserAgentRotator()
    
    # 3번마다 회전
    user_agent_1 = rotator.get_user_agent(rotate_every=3)
    user_agent_2 = rotator.get_user_agent(rotate_every=3)
    user_agent_3 = rotator.get_user_agent(rotate_every=3)
    
    # 처음 3번은 같은 User-Agent
    assert user_agent_1 == user_agent_2
    assert user_agent_2 == user_agent_3
    
    # 4번째는 회전 (3의 배수)
    user_agent_4 = rotator.get_user_agent(rotate_every=3)
    # (회전할 수도 있고 같을 수도 있음 - 랜덤이므로)


def test_user_agent_rotator_force_rotate():
    """강제 회전"""
    rotator = UserAgentRotator()
    
    user_agent_1 = rotator.get_user_agent()
    
    # 강제 회전
    user_agent_2 = rotator.force_rotate()
    
    # rotation_count 증가
    assert rotator.rotation_count == 2


def test_user_agent_rotator_get_headers():
    """헤더 생성"""
    rotator = UserAgentRotator()
    
    headers = rotator.get_headers()
    
    assert "User-Agent" in headers
    assert "Accept" in headers
    assert "Accept-Language" in headers
    assert "Accept-Encoding" in headers
    assert "Connection" in headers
    
    # User-Agent가 유효한지 확인
    assert "Mozilla" in headers["User-Agent"]


def test_user_agent_rotator_get_headers_rotate():
    """헤더 생성 시 회전"""
    rotator = UserAgentRotator()
    
    headers_1 = rotator.get_headers(rotate_every=1)
    headers_2 = rotator.get_headers(rotate_every=1)
    
    # User-Agent가 다를 수 있음 (랜덤)
    # rotation_count는 증가
    assert rotator.rotation_count == 2


# ============================================================================
# Test: Integration
# ============================================================================

def test_realistic_user_agent_rotation():
    """실전 User-Agent 회전"""
    generator = UserAgentGenerator()
    rotator = UserAgentRotator(generator)
    
    # 100번 요청 시뮬레이션
    user_agents = []
    
    for i in range(100):
        # 10번마다 회전
        user_agent = rotator.get_user_agent(rotate_every=10)
        user_agents.append(user_agent)
    
    # 100번 중 최소 5개 이상 다른 User-Agent
    unique_user_agents = set(user_agents)
    assert len(unique_user_agents) >= 5
    
    # 통계
    stats = generator.get_statistics()
    assert stats["total_generated"] >= 10


def test_browser_distribution():
    """브라우저 분포"""
    generator = UserAgentGenerator()
    
    # 100번 생성
    for _ in range(100):
        generator.generate_random()
    
    stats = generator.get_statistics()
    
    # Chrome, Firefox, Safari 모두 생성됨
    assert "chrome" in stats["by_browser"]
    assert "firefox" in stats["by_browser"]
    assert "safari" in stats["by_browser"]
    
    # 총합 확인
    total_by_browser = sum(stats["by_browser"].values())
    assert total_by_browser == 100


def test_os_distribution():
    """OS 분포"""
    generator = UserAgentGenerator()
    
    # 100번 생성
    for _ in range(100):
        generator.generate_random()
    
    stats = generator.get_statistics()
    
    # Windows, macOS 모두 생성됨
    assert "windows" in stats["by_os"]
    assert "macos" in stats["by_os"]


# ============================================================================
# Test: Edge Cases
# ============================================================================

def test_empty_rotation():
    """초기 상태 회전"""
    rotator = UserAgentRotator()
    
    # 초기 상태에서도 User-Agent 반환
    user_agent = rotator.get_user_agent()
    assert user_agent is not None


def test_large_rotate_every():
    """큰 rotate_every 값"""
    rotator = UserAgentRotator()
    
    # 1000번마다 회전
    user_agent_1 = rotator.get_user_agent(rotate_every=1000)
    user_agent_2 = rotator.get_user_agent(rotate_every=1000)
    
    # 처음 1000번은 같은 User-Agent
    assert user_agent_1 == user_agent_2


# ============================================================================
# Test: Factory
# ============================================================================

def test_create_user_agent_generator():
    """팩토리 함수 - 생성기"""
    generator = create_user_agent_generator()
    
    assert generator is not None
    assert isinstance(generator, UserAgentGenerator)
    
    user_agent = generator.generate_random()
    assert "Mozilla" in user_agent


def test_create_user_agent_rotator():
    """팩토리 함수 - 회전기"""
    rotator = create_user_agent_rotator()
    
    assert rotator is not None
    assert isinstance(rotator, UserAgentRotator)
    
    user_agent = rotator.get_user_agent()
    assert "Mozilla" in user_agent


def test_create_user_agent_rotator_with_generator():
    """팩토리 함수 - 커스텀 생성기"""
    generator = UserAgentGenerator()
    rotator = create_user_agent_rotator(generator=generator)
    
    assert rotator.generator is generator


# ============================================================================
# Test: Global Singletons
# ============================================================================

def test_get_random_user_agent():
    """글로벌 싱글톤 - 랜덤 User-Agent"""
    user_agent = get_random_user_agent()
    
    assert user_agent is not None
    assert "Mozilla" in user_agent


def test_get_rotating_user_agent():
    """글로벌 싱글톤 - 회전 User-Agent"""
    user_agent_1 = get_rotating_user_agent(rotate_every=1)
    user_agent_2 = get_rotating_user_agent(rotate_every=1)
    
    # 회전됨 (또는 동일할 수 있음 - 랜덤)
    assert user_agent_1 is not None
    assert user_agent_2 is not None


def test_global_singleton_consistency():
    """글로벌 싱글톤 일관성"""
    # 여러 번 호출해도 같은 싱글톤
    ua1 = get_random_user_agent()
    ua2 = get_random_user_agent()
    
    # 둘 다 유효
    assert "Mozilla" in ua1
    assert "Mozilla" in ua2


# ============================================================================
# Test: Specific Browser/OS Combinations
# ============================================================================

def test_chrome_windows_user_agent():
    """Chrome + Windows User-Agent"""
    generator = UserAgentGenerator()
    
    user_agent = generator.generate_by_browser_and_os(
        BrowserType.CHROME,
        OSType.WINDOWS
    )
    
    assert "Chrome" in user_agent
    assert "Windows" in user_agent


def test_firefox_macos_user_agent():
    """Firefox + macOS User-Agent"""
    generator = UserAgentGenerator()
    
    user_agent = generator.generate_by_browser_and_os(
        BrowserType.FIREFOX,
        OSType.MACOS
    )
    
    assert "Firefox" in user_agent
    assert "Mac OS X" in user_agent or "Macintosh" in user_agent


def test_safari_ios_user_agent():
    """Safari + iOS User-Agent"""
    generator = UserAgentGenerator()
    
    user_agent = generator.generate_by_browser_and_os(
        BrowserType.SAFARI,
        OSType.IOS
    )
    
    assert "Safari" in user_agent
    assert "iPhone" in user_agent or "iPad" in user_agent or "iOS" in user_agent


def test_chrome_android_user_agent():
    """Chrome + Android User-Agent"""
    generator = UserAgentGenerator()
    
    user_agent = generator.generate_by_browser_and_os(
        BrowserType.CHROME,
        OSType.ANDROID
    )
    
    assert "Chrome" in user_agent
    assert "Android" in user_agent
