# 초보자용 단계별 설치 안내 (PC + 아이폰)

이 문서는 코딩 경험이 없어도 `C:\GOOGLE_ANTIGRAVITY\변환기` 앱을 컴퓨터와 아이폰에서 바로 사용할 수 있도록 단계별로 안내합니다.

## 1단계: Python 설치 확인 (Windows PC)
1. 시작 메뉴에서 **PowerShell** 또는 **명령 프롬프트(cmd)** 를 엽니다.
2. 아래 명령어를 입력해 Python 버전을 확인합니다.
   ```powershell
   python --version
   ```
3. `Python 3.10` 이상이 출력되면 준비 완료입니다.
   - 만약 설치되어 있지 않다면 https://www.python.org/downloads/ 에서 설치하고, 설치 첫 화면의 **`Add Python to PATH`** 를 반드시 체크하세요.

## 2단계: 필수 패키지 설치 (최초 1회)
이미 설치된 환경이라면 건너뛰어도 됩니다. 새 PC에서 설치할 때는 아래 명령어를 실행합니다.
```powershell
cd C:\GOOGLE_ANTIGRAVITY\변환기
python -m pip install -r requirements.txt
```

## 3단계: 변환 서버 실행
가장 쉬운 방법은 폴더 안의 **`start_server.bat`** 을 더블클릭하는 것입니다.
또는 PowerShell에서 아래 명령을 실행합니다.
```powershell
cd C:\GOOGLE_ANTIGRAVITY\변환기
python -m uvicorn server.app:app --host 0.0.0.0 --port 8000
```
검은 창(터미널)이 열려 있는 동안 서버가 작동합니다.

## 4단계: 컴퓨터에서 접속
브라우저(Chrome, Edge 등) 주소창에 아래 주소를 입력합니다.
- **http://localhost:8000**

> 인터넷/서버 없이 간단한 HTML만 미리 보려면 `frontend\index.html`을 직접 더블클릭해 열 수도 있습니다. (그림→PDF 등 일부 기능은 브라우저에서 단독 동작하며, Office/HWPX 변환은 서버 연결 시 동작합니다.)

## 5단계: 아이폰에서 접속 및 앱처럼 설치 (PWA)
1. 컴퓨터와 아이폰이 **같은 Wi-Fi** 에 연결되어 있어야 합니다.
2. 컴퓨터 PowerShell에서 `ipconfig` 를 입력해 **IPv4 주소**를 확인합니다 (예: `192.168.0.15`).
   - 서버 실행 시 터미널과 앱 상단 `설치·보안` 탭에서도 아이폰 접속 주소를 자동으로 보여줍니다.
3. 아이폰 **Safari** 브라우저 주소창에 `http://192.168.0.15:8000` 처럼 입력합니다.
4. 하단 **공유 버튼(□↑)** → **홈 화면에 추가** → **추가**를 누르면 일반 앱처럼 아이콘이 생성됩니다.

> 접속이 안 될 경우: Windows 방화벽 팝업이 뜨면 **개인 네트워크 허용**을 선택하세요.

## 6단계: 선택 사항 (고급 OCR / LibreOffice)
- **스캔 PDF OCR 품질 향상**: Tesseract OCR 설치 후 `pip install pytesseract` 실행 (한국어 언어팩 `kor.traineddata` 추가).
- **Office 원본 서식 정밀 PDF 변환**: LibreOffice 설치 시 `.docx/.xlsx/.pptx` 변환 품질이 더욱 높아집니다.
