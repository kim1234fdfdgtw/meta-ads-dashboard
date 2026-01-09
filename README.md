# Meta Ads 베스트 소재 대시보드

날짜 선택 → 실시간 조회 → 엑셀 다운로드

## 📸 주요 기능

- **날짜 자유 선택**: 시작일/종료일 직접 선택 또는 빠른 선택 (7일/30일/90일)
- **실시간 조회**: 버튼 클릭 → Meta API 호출 → 결과 표시
- **썸네일 이미지**: 소재별 이미지 바로 확인
- **엑셀 다운로드**: 이미지 포함된 엑셀 파일 생성
- **필터 옵션**: 광고 상태, 정렬 기준, 표시 개수

## 🚀 배포 방법

### 방법 1: Streamlit Cloud (무료, 추천)

1. **GitHub에 코드 업로드**
   ```bash
   git init
   git add .
   git commit -m "Meta Ads Dashboard"
   git remote add origin https://github.com/YOUR_USERNAME/meta-ads-dashboard.git
   git push -u origin main
   ```

2. **Streamlit Cloud 연결**
   - https://share.streamlit.io 접속
   - GitHub 계정 연결
   - 레포지토리 선택 → Deploy

3. **Secrets 설정** (선택사항)
   - Streamlit Cloud → 앱 설정 → Secrets
   - `secrets.toml.example` 내용 붙여넣기 (토큰 수정)

4. **URL 공유**
   - `https://your-app-name.streamlit.app`

### 방법 2: 로컬 실행

```bash
# 가상환경 생성
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 의존성 설치
pip install -r requirements.txt

# 실행
streamlit run app.py
```

브라우저에서 `http://localhost:8501` 접속

### 방법 3: 사내 서버 배포

```bash
# 백그라운드 실행
nohup streamlit run app.py --server.port 8080 &

# 또는 Docker
docker build -t meta-dashboard .
docker run -p 8080:8501 meta-dashboard
```

## 🔑 API 인증

### Access Token 발급

1. [Meta Business Suite](https://business.facebook.com/) 접속
2. 설정 → 비즈니스 설정 → 시스템 사용자
3. 새 시스템 사용자 추가
4. 토큰 생성 (권한: `ads_read`)

### 필요 권한

- `ads_read`: 광고 데이터 읽기
- `business_management`: 비즈니스 계정 접근

### 토큰 보안

⚠️ **Access Token을 코드에 직접 넣지 마세요!**

- Streamlit Cloud: Settings → Secrets 사용
- 로컬: `.streamlit/secrets.toml` 파일 (gitignore)

## 📁 파일 구조

```
meta_dashboard/
├── app.py                 # 메인 앱
├── requirements.txt       # 의존성
├── secrets.toml.example   # 시크릿 예시
└── README.md             # 이 파일
```

## 🛠️ 커스터마이징

### 전환 액션 타입 추가

`app.py` 상단의 `CONVERSION_ACTIONS` 리스트 수정:

```python
CONVERSION_ACTIONS = [
    "purchase",
    "lead",
    "your_custom_event",  # 추가
    ...
]
```

### 기본 날짜 범위 변경

```python
# 기본값: 최근 30일
default_end = date.today() - timedelta(days=1)
default_start = default_end - timedelta(days=29)  # 변경
```

## ❓ FAQ

**Q: 데이터가 안 나와요**
- 토큰 만료 확인 (60일 후 만료)
- 계정 ID 확인 (`act_` 포함)
- 해당 기간에 광고 집행 여부 확인

**Q: 이미지가 안 보여요**
- API Rate Limit 일시적 초과 가능
- 잠시 후 다시 시도

**Q: 엑셀 다운로드가 느려요**
- 이미지 다운로드 때문
- 상위 N개를 줄이면 빨라짐
