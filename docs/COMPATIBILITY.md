# 형식별 호환성 및 HWPX XML 규격 안내

## 1. 한글 문서(HWPX) XML 버전 비교
| 구분 | 대상 버전 | XML 규격 | 패키지 구조 |
| --- | --- | --- | --- |
| 한글 2018 (XML 1.2) | 한컴오피스 2018 | OWPML XML 1.2 (`header`/`section` `version="1.2"`) | ZIP 기반 (`mimetype`, `META-INF/container.xml`, `Contents/content.hpf`, `Contents/header.xml`, `Contents/section0.xml`, `version.xml`) |
| 한글 2020 (XML 1.5) | 한컴오피스 2020/2022/2024 | OWPML XML 1.5 (`header`/`section` `version="1.5"`) | ZIP 기반 (동일 표준 컨테이너, 확장 스타일 및 버전 선언) |

> **중요 안내 (`.hwp` 바이너리)**
> 구형 `.hwp` 바이너리 형식은 독자 규격이며 본 프로젝트는 **표준 `.hwpx`(XML)** 만 생성·변환합니다. 기존 `.hwp` 파일은 한글 프로그램에서 `다른 이름으로 저장 → 한글 표준 문서(.hwpx)`로 저장한 뒤 업로드해 주세요.

## 2. 형식별 지원 매트릭스
| 변환 | 입력 | 출력 | 엔진 | 비고 |
| --- | --- | --- | --- | --- |
| PDF → 그림 | `.pdf` | `.png`, `.jpg`, `.zip` | PyMuPDF + Pillow | 다중 페이지는 ZIP 자동 압축 |
| PDF → 워드 | `.pdf` | `.docx` | PyMuPDF + pdfplumber + python-docx | 표 자동 인식 반영 |
| PDF → 엑셀 | `.xlsx` | `.xlsx` | pdfplumber + openpyxl | 페이지별/표별 시트 자동 분리 |
| PDF → 한글 2018 | `.pdf` | `.hwpx` | hwpx_builder (1.2) | 텍스트 및 표 구조 보존 |
| PDF → 한글 2020 | `.pdf` | `.hwpx` | hwpx_builder (1.5) | 텍스트 및 표 구조 보존 |
| 한글 → PDF | `.hwpx` | `.pdf` | XML 파서 + PyMuPDF | 한글 폰트(`malgun.ttf` 등) 자동 적용 |
| 워드 → PDF | `.docx` | `.pdf` | python-docx + PyMuPDF | 문단/표 렌더링 |
| 엑셀 → PDF | `.xlsx` | `.pdf` | openpyxl + PyMuPDF | 시트별 표 렌더링 |
| 파워포인트 → PDF | `.pptx` | `.pdf` | python-pptx + PyMuPDF | 슬라이드별 가로 레이아웃 |
| 그림 → PDF | `.png/.jpg/.webp/.bmp` | `.pdf` | Pillow + PyMuPDF | 용량 최적화 프리셋 지원 |
| 텍스트 → PDF | `.txt/.md/.csv` | `.pdf` | PyMuPDF | UTF-8 / CP949 자동 감지 |
| PDF 병합 | `.pdf` × N | `.pdf` | PyMuPDF | 파일 순서 지정 가능 |
| 페이지 선택/회전 | `.pdf` | `.pdf` | PyMuPDF | 범위(`1-3,5`), 회전(`90/180/270`) |

## 3. 자동 호환성 테스트 실행
```powershell
cd C:\GOOGLE_ANTIGRAVITY\변환기
python tests/test_compatibility.py
```
테스트 스크립트는 임시 샘플 파일을 자동 생성하여 PDF↔그림/워드/엑셀/파워포인트/한글(1.2/1.5)/텍스트, PDF 병합, 페이지 선택/회전, 파일 최적화까지 전 과정을 검증합니다.
