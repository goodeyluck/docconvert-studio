---
name: doc-converter-pro
description: "PC 및 아이폰(PWA) 동시 지원 올인원 문서 변환기 마스터 스킬. PDF↔그림/워드/엑셀/파워포인트/텍스트/한글(HWPX XML 1.2/1.5) 변환, OCR/표 자동 인식, PDF 병합/회전/최적화, Python FastAPI 변환 서버 및 반응형 대시보드 웹앱 구성을 다룹니다."
---

# 올인원 문서 변환기 (DocConvert Studio) — 종합 스킬 파일

이 폴더(`C:\GOOGLE_ANTIGRAVITY\변환기`)는 **PC(Windows HTML/웹앱)** 와 **아이폰(iOS Safari PWA)** 에서 동시에 사용할 수 있는 반응형 대시보드형 문서 변환기 프로젝트와 종합 스킬 문서를 포함합니다.

## 디렉터리 구조

```text
C:\GOOGLE_ANTIGRAVITY\변환기\
├── SKILL.md                    # 종합 마스터 스킬 문서 (현재 파일)
├── requirements.txt            # Python 패키지 목록
├── start_server.bat            # Windows 초보자용 원클릭 서버 실행 스크립트
├── docs/
│   ├── SETUP_GUIDE.md          # 초보자용 단계별 설치 안내 (PC + 아이폰)
│   ├── COMPATIBILITY.md        # 형식별 호환성 테스트 및 XML 1.2 / 1.5 규격 안내
│   └── SECURITY.md             # 파일 보안, 인증 및 자동 삭제 정책
├── server/
│   ├── __init__.py
│   ├── app.py                  # FastAPI 변환 서버 + 정적 PWA 서빙 + 동기화/인증 API
│   ├── converter.py            # PDF↔Office/Image/Text/HWPX(XML 1.2 & 1.5) 변환 엔진
│   └── hwpx_builder.py         # HWPX (한글 2018 XML 1.2 / 한글 2020 XML 1.5) XML 빌더
├── frontend/
│   ├── index.html              # PC/모바일 반응형 대시보드 웹앱 (독립 실행 가능)
│   ├── styles.css              # 반응형 대시보드 디자인 시스템 (다크/라이트 모드)
│   ├── app.js                  # 대시보드 UI, 로그인/동기화, 일괄 변환, 공유(Web Share)
│   ├── manifest.json           # PWA 설치 매니페스트 (iOS/PC 홈 화면 추가)
│   ├── sw.js                   # 오프라인 지원 Service Worker
│   └── icons/
│       └── icon.svg            # PWA 앱 아이콘
└── tests/
    └── test_compatibility.py   # 형식별 호환성 자동 검증 스크립트
```

## 1. 앱 기본 환경
- **아이폰 및 컴퓨터 동시 지원**: 반응형 CSS Grid/Flex 레이아웃, safe-area inset(iOS 노치/홈 인디케이터 대응), 터치 타깃 44px 이상.
- **대시보드형 반응형 웹앱**: `frontend/index.html`을 단독 HTML로 열거나 Python 서버(`http://localhost:8000` / 같은 Wi-Fi의 PC IP)로 접속하여 사용.
- **PWA 설치 지원**: `manifest.json`, `sw.js`, iOS `apple-mobile-web-app-capable` 메타 태그 완비.
- **로그인 및 데이터 동기화**: 이메일/닉네임 기반 간편 계정 로그인(PBKDF2 해시 비밀번호, 서버 `data/users.json` + 토큰 인증). 최근 변환 내역 및 환경 설정을 서버와 자동 동기화하며 오프라인 시 `localStorage`에 캐시.

## 2. PDF에서 다른 파일로 변환
| 변환 방향 | 출력 형식 | 사용 엔진 |
| --- | --- | --- |
| PDF → 그림 | PNG / JPG (단일 또는 ZIP) | `PyMuPDF (fitz)` + `Pillow` |
| PDF → 워드 | `.docx` | `PyMuPDF` + `pdfplumber`(표) + `python-docx` |
| PDF → 엑셀 | `.xlsx` | `pdfplumber`(표 자동 추출) + `openpyxl` |
| PDF → 한글 2018 | `.hwpx` (OWPML XML 1.2) | `server/hwpx_builder.py` (version `1.2`) |
| PDF → 한글 2020 | `.hwpx` (OWPML XML 1.5) | `server/hwpx_builder.py` (version `1.5`) |

> **참고 (`.hwp` vs `.hwpx`)**: 이 프로젝트는 개방형 표준인 **HWPX(ZIP + XML)** 만 생성/편집합니다. 구형 바이너리 `.hwp` 파일은 직접 생성하지 않으며, 한글 프로그램에서 `다른 이름으로 저장 → HWPX`로 변환한 파일을 입력으로 권장합니다.

## 3. 다른 파일에서 PDF로 변환
| 변환 방향 | 입력 형식 | 사용 엔진 |
| --- | --- | --- |
| 한글 → PDF | `.hwpx` | XML 텍스트/표 파싱 + `PyMuPDF` 렌더링 (한글 폰트 자동 탐색) |
| 워드 → PDF | `.docx` | `python-docx` 텍스트/표 추출 + `PyMuPDF` 렌더링 (LibreOffice 설치 시 우선 사용 가능) |
| 엑셀 → PDF | `.xlsx` | `openpyxl` 시트/표 추출 + `PyMuPDF` 가로/세로 표 렌더링 |
| 파워포인트 → PDF | `.pptx` | `python-pptx` 슬라이드 텍스트/표/이미지 추출 + `PyMuPDF` 렌더링 |
| 그림 → PDF | `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp` | `Pillow` + `PyMuPDF` (용량 최적화 옵션 적용) |
| 텍스트 → PDF | `.txt`, `.md`, `.csv` | `PyMuPDF` (UTF-8 / CP949 자동 감지 + 맑은 고딕 한글 폰트) |

## 4. 대시보드 구성
- **PC용 왼쪽 사이드바**: 변환기, PDF 병합·편집, 최근 변환 내역, 환경 설정, 설치·보안 안내.
- **모바일용 터치 최적화 메뉴**: 화면 하단 고정 내비게이션 바 + 큰 터치 버튼.
- **파일 업로드 및 미리보기**: 드래그 앤 드롭, 다중 파일 선택, 이미지 썸네일/텍스트/PDF 페이지 정보 즉시 미리보기.
- **변환 진행률**: 개별/일괄 변환 실시간 진행 상태 바 및 단계별 상태 배지.
- **최근 변환 내역**: 파일명, 변환 형식, 원본/결과 용량, 시각, 검색·필터, 재다운로드·삭제·서버 동기화.
- **환경 설정**: 다크/라이트 테마, 기본 출력 형식, OCR 기본값, 자동 삭제 보관 시간(분), 서버 주소, 계정 동기화.

## 5. 고급 기능
- **OCR 및 표 자동 인식**: `pdfplumber` 기반 표 자동 감지(Word/Excel/HWPX 반영). Tesseract OCR(`pytesseract`)이 설치된 경우 스캔 PDF 이미지 텍스트 자동 인식 지원(미설치 시 안내 메시지와 함께 일반 텍스트 추출로 안전 폴백).
- **여러 파일 일괄 변환**: 여러 파일을 큐에 추가하고 한 번에 변환 및 ZIP 다운로드.
- **PDF 병합**: 2개 이상의 PDF 파일 순서를 위/아래로 조정하여 하나의 PDF로 병합.
- **페이지 선택 및 회전**: 예: `1-3, 5` 범위 지정 및 `0° / 90° / 180° / 270°` 회전 적용.
- **파일 용량 최적화**: `high`(고화질) / `balanced`(균형) / `small`(초저용량) 프리셋에 따라 이미지 해상도 및 PDF deflate/garbage 최적화.
- **변환 파일 다운로드 및 공유**: 직접 다운로드 + 아이폰/모바일 네이티브 **Web Share API** 공유 시트 연동.

## 6. 개발 환경과 보안
- **초보자용 단계별 설치 안내**: `docs/SETUP_GUIDE.md` 및 앱 내 `설치·보안` 탭.
- **Python 기반 변환 서버**: FastAPI + Uvicorn (`server/app.py`), 기본 포트 `8000`, `0.0.0.0` 바인딩으로 같은 Wi-Fi 아이폰 접속 지원.
- **파일 보안 및 자동 삭제**: 업로드/결과 파일은 UUID 난수 파일명으로 격리 저장되며 경로 탐색(`../`) 차단, 확장자/용량(기본 50MB) 검증, 백그라운드 정리 작업으로 설정 시간(기본 30분) 경과 파일 자동 영구 삭제.
- **형식별 호환성 테스트**: `tests/test_compatibility.py`로 모든 변환 파이프라인을 자동 생성 샘플로 검증.

## 빠른 실행 명령

```powershell
# 1. 서버 실행 (PC + 같은 Wi-Fi 아이폰 접속)
cd C:\GOOGLE_ANTIGRAVITY\변환기
python -m uvicorn server.app:app --host 0.0.0.0 --port 8000

# 2. 형식별 호환성 테스트 실행
python -m pytest tests/test_compatibility.py
# 또는 pytest 미설치 시:
python tests/test_compatibility.py
```
