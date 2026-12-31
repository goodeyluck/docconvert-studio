# 클라우드 배포 안내 (PC 꺼져 있어도 아이폰 앱처럼 24시간 사용)

이 안내는 **Render (무료 HTTPS 클라우드)** 기준으로 작성되었습니다. 배포가 끝나면 `https://앱이름.onrender.com` 같은 주소가 발급되며, 아이폰에서 **홈 화면에 추가**하면 언제 어디서나(5G/LTE 포함) 진짜 앱처럼 사용할 수 있습니다.

## 1단계: GitHub에 프로젝트 올리기
1. https://github.com 에 로그인 후 **New repository** 를 클릭합니다.
2. Repository name에 `docconvert-studio` 를 입력하고 **Create repository** 를 누릅니다.
   - 개인 문서용이라면 **Private** 선택을 권장합니다.
3. PowerShell에서 아래 명령어를 실행합니다.
   ```powershell
   cd C:\GOOGLE_ANTIGRAVITY\변환기
   git init
   git add .
   git commit -m "Initial commit: DocConvert Studio"
   git branch -M main
   git remote add origin https://github.com/내아이디/docconvert-studio.git
   git push -u origin main
   ```

## 2단계: Render에서 무료 배포하기
1. https://render.com 접속 → **GitHub 계정으로 로그인**합니다.
2. 우측 상단 **New + → Blueprint** (또는 **Web Service**) 를 선택합니다.
3. 방금 만든 `docconvert-studio` 저장소를 연결합니다.
4. `render.yaml` 과 `Dockerfile` 이 자동 인식됩니다.
   - 플랜: **Free** 선택
5. **Deploy / Apply** 를 누르고 3~5분 정도 기다립니다.
6. 배포가 완료되면 상단에 **`https://docconvert-studio-xxxx.onrender.com`** 주소가 표시됩니다!

## 3단계: 아이폰에 앱처럼 설치하기
1. 아이폰 **Safari** 로 위 `https://...onrender.com` 주소에 접속합니다.
2. 하단 **공유 버튼(□↑)** → **홈 화면에 추가** → **추가**를 누릅니다.
3. 바탕화면의 **`문서변환기`** 아이콘으로 언제 어디서나 실행할 수 있습니다!

## 알아두면 좋은 점
- **무료 플랜 절전 모드**: Render 무료 플랜은 15분 동안 접속이 없으면 잠들었다가, 다시 열 때 첫 접속이 약 20~30초 정도 걸릴 수 있습니다.
- **한글 폰트 자동 포함**: `Dockerfile` 에 나눔고딕(`fonts-nanum`)이 설치되어 클라우드에서도 한글→PDF 변환이 깨지지 않습니다.
- **보안**: 업로드 파일은 변환 후 기본 30분이 지나면 자동 삭제됩니다.
