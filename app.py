# -*- coding: utf-8 -*-
"""
Meta Ads 베스트 소재 대시보드
- 날짜 선택 → 실시간 조회
- 썸네일 이미지 표시
- 엑셀 다운로드
"""
import streamlit as st
import pandas as pd
import requests
import json
from datetime import date, timedelta
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import base64

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, Border, Side, PatternFill
from PIL import Image
import tempfile
import os

# =========================================================
# 페이지 설정
# =========================================================
st.set_page_config(
    page_title="Meta Ads 베스트 소재",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =========================================================
# 스타일
# =========================================================
st.markdown("""
<style>
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 10px;
        color: white;
        text-align: center;
    }
    .metric-value {
        font-size: 28px;
        font-weight: bold;
    }
    .metric-label {
        font-size: 14px;
        opacity: 0.9;
    }
    .creative-card {
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 15px;
        margin: 10px 0;
        background: white;
    }
    .status-active { color: #28a745; font-weight: bold; }
    .status-paused { color: #ffc107; font-weight: bold; }
    .status-archived { color: #6c757d; font-weight: bold; }
</style>
""", unsafe_allow_html=True)

# =========================================================
# API 설정
# =========================================================
META_GRAPH = "https://graph.facebook.com"
META_VERSION = "v21.0"

# 전환 액션 타입
CONVERSION_ACTIONS = [
    "purchase", "lead", "complete_registration", "add_to_cart",
    "initiate_checkout", "subscribe", "omni_purchase", 
    "omni_complete_registration", "offsite_conversion.fb_pixel_purchase",
    "offsite_conversion.fb_pixel_lead",
]

# =========================================================
# API 함수
# =========================================================

@st.cache_data(ttl=300, show_spinner=False)
def meta_get(url, params_tuple, timeout=60):
    """Meta API 호출 (캐싱)"""
    params = dict(params_tuple)
    
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            j = r.json()
            
            if r.status_code >= 400:
                err = j.get("error", {})
                err_code = err.get("code", 0)
                err_msg = err.get("message", str(j))
                
                if err_code in [17, 80000, 80001, 80002]:
                    time.sleep(30)
                    continue
                
                return {"error": err_msg}
            
            return j
            
        except Exception as e:
            if attempt < 2:
                time.sleep(5)
                continue
            return {"error": str(e)}
    
    return {"error": "Max retries exceeded"}


def fetch_ad_insights(token, account_id, since, until, status_filter, progress_bar=None):
    """광고 인사이트 조회"""
    
    if not account_id.startswith("act_"):
        account_id = "act_" + account_id
    
    if status_filter == "ACTIVE_ONLY":
        effective_statuses = ["ACTIVE"]
    else:
        effective_statuses = ["ACTIVE", "PAUSED", "ARCHIVED", "CAMPAIGN_PAUSED", "ADSET_PAUSED"]
    
    url = f"{META_GRAPH}/{META_VERSION}/{account_id}/ads"
    params = {
        "access_token": token,
        "fields": ",".join([
            "id", "name", "status", "effective_status",
            "creative{id,name,thumbnail_url}",
            f"insights.time_range({{'since':'{since}','until':'{until}'}}){{impressions,clicks,spend,actions,date_start,date_stop}}"
        ]),
        "limit": 100,
        "effective_status": json.dumps(effective_statuses),
    }
    
    all_ads = []
    page = 0
    
    while url:
        params_tuple = tuple(sorted(params.items()))
        data = meta_get(url, params_tuple)
        
        if "error" in data:
            return None, data["error"]
        
        all_ads.extend(data.get("data", []))
        page += 1
        
        if progress_bar:
            progress_bar.progress(min(page * 20, 90), text=f"페이지 {page} 로딩... ({len(all_ads)}개)")
        
        paging = data.get("paging", {})
        url = paging.get("next")
        params = {}
    
    return all_ads, None


def parse_ad_data(ads, sort_by="비용", ascending=False):
    """광고 데이터 파싱"""
    rows = []
    
    for ad in ads:
        ad_id = ad.get("id")
        ad_name = ad.get("name", "")
        ad_status = ad.get("effective_status", "")
        
        creative = ad.get("creative") or {}
        creative_id = creative.get("id")
        thumbnail_url = creative.get("thumbnail_url")
        
        insights = ad.get("insights", {}).get("data", [])
        if not insights:
            continue
        
        insight = insights[0]
        impressions = int(insight.get("impressions", 0))
        clicks = int(insight.get("clicks", 0))
        spend = float(insight.get("spend", 0))
        
        conversions = 0
        for action in insight.get("actions", []):
            if action.get("action_type") in CONVERSION_ACTIONS:
                conversions += int(action.get("value", 0))
        
        rows.append({
            "ad_id": ad_id,
            "ad_name": ad_name,
            "ad_status": ad_status,
            "creative_id": creative_id,
            "thumbnail_url": thumbnail_url,
            "노출": impressions,
            "클릭": clicks,
            "비용": spend,
            "전환": conversions,
        })
    
    df = pd.DataFrame(rows)
    
    if df.empty:
        return df
    
    df["CTR"] = (df["클릭"] / df["노출"] * 100).round(2).fillna(0)
    df["CPC"] = (df["비용"] / df["클릭"]).round(0).fillna(0).replace([float('inf')], 0)
    df["CVR"] = (df["전환"] / df["클릭"] * 100).round(2).fillna(0).replace([float('inf')], 0)
    df["CPM"] = (df["비용"] / df["노출"] * 1000).round(0).fillna(0).replace([float('inf')], 0)
    
    df = df.sort_values(sort_by, ascending=ascending).reset_index(drop=True)
    
    return df


@st.cache_data(ttl=600, show_spinner=False)
def get_thumbnail(creative_id, token):
    """썸네일 URL 가져오기 (캐싱)"""
    if not creative_id:
        return None
    
    try:
        url = f"{META_GRAPH}/{META_VERSION}/{creative_id}"
        params = {
            "access_token": token,
            "fields": "thumbnail_url",
            "thumbnail_width": 200,
            "thumbnail_height": 200,
        }
        
        r = requests.get(url, params=params, timeout=15)
        if r.status_code >= 400:
            return None
        
        data = r.json()
        return data.get("thumbnail_url")
        
    except:
        return None


def download_image_as_pil(url):
    """이미지 다운로드하여 PIL Image로 반환"""
    try:
        r = requests.get(url, timeout=15)
        if r.status_code >= 400:
            return None
        img = Image.open(BytesIO(r.content))
        if img.mode != "RGB":
            img = img.convert("RGB")
        return img
    except:
        return None


def create_excel_download(df, token, since, until):
    """엑셀 파일 생성 (다운로드용)"""
    
    wb = Workbook()
    ws = wb.active
    ws.title = "베스트 소재"
    
    # 스타일
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left = Alignment(horizontal='left', vertical='center', wrap_text=True)
    
    # 기간 정보
    ws.merge_cells('A1:K1')
    ws.cell(row=1, column=1, value=f"📅 조회 기간: {since} ~ {until}").font = Font(bold=True, size=12)
    ws.cell(row=1, column=1).alignment = Alignment(horizontal='center')
    
    # 헤더
    headers = ["순위", "소재", "소재명", "상태", "노출", "클릭", "CTR(%)", "비용", "CPC", "전환", "CVR(%)"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        cell.alignment = center
    
    # 열 너비
    widths = {'A': 6, 'B': 18, 'C': 40, 'D': 12, 'E': 12, 'F': 10, 'G': 10, 'H': 15, 'I': 10, 'J': 10, 'K': 10}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    
    ws.row_dimensions[2].height = 25
    
    # 임시 디렉토리
    temp_dir = tempfile.mkdtemp()
    
    # 데이터
    status_map = {
        "ACTIVE": "🟢 운영중",
        "PAUSED": "⏸️ 일시중지",
        "ARCHIVED": "📦 보관",
        "CAMPAIGN_PAUSED": "⏸️ 캠페인중지",
        "ADSET_PAUSED": "⏸️ 광고세트중지",
    }
    
    for idx, row in df.iterrows():
        excel_row = idx + 3
        ws.row_dimensions[excel_row].height = 90
        
        # 순위
        ws.cell(row=excel_row, column=1, value=idx + 1).alignment = center
        ws.cell(row=excel_row, column=1).border = border
        
        # 이미지
        creative_id = row.get("creative_id")
        thumb_url = get_thumbnail(creative_id, token) if creative_id else None
        
        if thumb_url:
            img = download_image_as_pil(thumb_url)
            if img:
                img = img.resize((100, 100), Image.Resampling.LANCZOS)
                img_path = os.path.join(temp_dir, f"{creative_id}.jpg")
                img.save(img_path, "JPEG", quality=90)
                
                xl_img = XLImage(img_path)
                xl_img.width = 100
                xl_img.height = 100
                ws.add_image(xl_img, f"B{excel_row}")
            else:
                ws.cell(row=excel_row, column=2, value="(없음)").alignment = center
        else:
            ws.cell(row=excel_row, column=2, value="(없음)").alignment = center
        
        ws.cell(row=excel_row, column=2).border = border
        
        # 데이터
        data = [
            (3, row.get("ad_name", ""), left),
            (4, status_map.get(row.get("ad_status", ""), row.get("ad_status", "")), center),
            (5, f"{row.get('노출', 0):,}", center),
            (6, f"{row.get('클릭', 0):,}", center),
            (7, f"{row.get('CTR', 0):.2f}%", center),
            (8, f"₩{row.get('비용', 0):,.0f}", center),
            (9, f"₩{row.get('CPC', 0):,.0f}", center),
            (10, f"{row.get('전환', 0):,}", center),
            (11, f"{row.get('CVR', 0):.2f}%", center),
        ]
        
        for col, val, align in data:
            cell = ws.cell(row=excel_row, column=col, value=val)
            cell.alignment = align
            cell.border = border
    
    # 메모리에 저장
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    
    return output

# =========================================================
# 사이드바 - 설정
# =========================================================
st.sidebar.title("⚙️ 설정")

# 인증 정보
st.sidebar.subheader("🔑 Meta API 인증")

# secrets에서 가져오거나 직접 입력
default_token = st.secrets.get("META_ACCESS_TOKEN", "") if hasattr(st, 'secrets') else ""
default_account = st.secrets.get("META_AD_ACCOUNT_ID", "") if hasattr(st, 'secrets') else ""

access_token = st.sidebar.text_input(
    "Access Token",
    value=default_token,
    type="password",
    help="Meta Graph API Access Token"
)

ad_account_id = st.sidebar.text_input(
    "Ad Account ID", 
    value=default_account,
    placeholder="act_1234567890",
    help="광고 계정 ID (act_ 포함)"
)

st.sidebar.divider()

# 날짜 설정
st.sidebar.subheader("📅 조회 기간")

col1, col2 = st.sidebar.columns(2)

# 기본값: 최근 30일
default_end = date.today() - timedelta(days=1)
default_start = default_end - timedelta(days=29)

with col1:
    start_date = st.date_input("시작일", value=default_start)
with col2:
    end_date = st.date_input("종료일", value=default_end)

# 빠른 선택 버튼
st.sidebar.caption("빠른 선택")
quick_cols = st.sidebar.columns(3)

with quick_cols[0]:
    if st.button("최근 7일", use_container_width=True):
        st.session_state['quick_range'] = 7
        st.rerun()

with quick_cols[1]:
    if st.button("최근 30일", use_container_width=True):
        st.session_state['quick_range'] = 30
        st.rerun()

with quick_cols[2]:
    if st.button("최근 90일", use_container_width=True):
        st.session_state['quick_range'] = 90
        st.rerun()

# 빠른 선택 적용
if 'quick_range' in st.session_state:
    days = st.session_state.pop('quick_range')
    end_date = date.today() - timedelta(days=1)
    start_date = end_date - timedelta(days=days-1)

st.sidebar.divider()

# 필터 옵션
st.sidebar.subheader("🎯 필터 옵션")

status_filter = st.sidebar.selectbox(
    "광고 상태",
    options=["ALL", "ACTIVE_ONLY"],
    format_func=lambda x: "전체 (과거 포함)" if x == "ALL" else "운영중만",
    help="ALL: 일시중지/보관 광고 포함"
)

sort_by = st.sidebar.selectbox(
    "정렬 기준",
    options=["비용", "노출", "클릭", "전환", "CTR", "CVR", "CPC"],
    index=0
)

top_n = st.sidebar.slider("상위 N개", min_value=10, max_value=100, value=30, step=10)

# =========================================================
# 메인 화면
# =========================================================
st.title("📊 Meta Ads 베스트 소재 리포트")
st.caption(f"조회 기간: **{start_date}** ~ **{end_date}**")

# 조회 버튼
if st.button("🔍 데이터 조회", type="primary", use_container_width=True):
    
    # 유효성 검사
    if not access_token:
        st.error("❌ Access Token을 입력해주세요.")
        st.stop()
    
    if not ad_account_id:
        st.error("❌ Ad Account ID를 입력해주세요.")
        st.stop()
    
    if start_date > end_date:
        st.error("❌ 시작일이 종료일보다 늦습니다.")
        st.stop()
    
    # 조회 시작
    since = start_date.strftime("%Y-%m-%d")
    until = end_date.strftime("%Y-%m-%d")
    
    progress = st.progress(0, text="데이터 조회 중...")
    
    # API 호출
    ads, error = fetch_ad_insights(
        access_token, ad_account_id, since, until, status_filter, progress
    )
    
    if error:
        progress.empty()
        st.error(f"❌ API 오류: {error}")
        st.stop()
    
    if not ads:
        progress.empty()
        st.warning("⚠️ 조회된 광고가 없습니다.")
        st.stop()
    
    progress.progress(95, text="데이터 처리 중...")
    
    # 파싱
    df = parse_ad_data(ads, sort_by=sort_by, ascending=False)
    
    if df.empty:
        progress.empty()
        st.warning("⚠️ 해당 기간에 성과 데이터가 없습니다.")
        st.stop()
    
    progress.progress(100, text="완료!")
    time.sleep(0.3)
    progress.empty()
    
    # 세션에 저장
    st.session_state['df'] = df
    st.session_state['since'] = since
    st.session_state['until'] = until
    st.session_state['token'] = access_token

# 결과 표시
if 'df' in st.session_state:
    df = st.session_state['df']
    since = st.session_state['since']
    until = st.session_state['until']
    token = st.session_state['token']
    
    # 요약 메트릭
    st.subheader("📈 성과 요약")
    
    m1, m2, m3, m4, m5 = st.columns(5)
    
    with m1:
        st.metric("총 소재", f"{len(df):,}개")
    with m2:
        st.metric("총 노출", f"{df['노출'].sum():,}")
    with m3:
        st.metric("총 클릭", f"{df['클릭'].sum():,}")
    with m4:
        st.metric("총 비용", f"₩{df['비용'].sum():,.0f}")
    with m5:
        st.metric("총 전환", f"{df['전환'].sum():,}")
    
    st.divider()
    
    # 엑셀 다운로드
    col_dl, col_info = st.columns([1, 3])
    
    with col_dl:
        with st.spinner("엑셀 생성 중..."):
            excel_data = create_excel_download(df.head(top_n), token, since, until)
        
        st.download_button(
            label="📥 엑셀 다운로드",
            data=excel_data,
            file_name=f"meta_best_creatives_{since}_{until}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary"
        )
    
    with col_info:
        st.caption(f"상위 {top_n}개 소재 (이미지 포함)")
    
    st.divider()
    
    # 소재 리스트
    st.subheader(f"🏆 베스트 소재 Top {top_n}")
    
    df_display = df.head(top_n).copy()
    
    # 상태 아이콘 매핑
    status_icons = {
        "ACTIVE": "🟢",
        "PAUSED": "⏸️",
        "ARCHIVED": "📦",
        "CAMPAIGN_PAUSED": "⏸️",
        "ADSET_PAUSED": "⏸️",
    }
    
    # 테이블 형태로 표시
    for idx, row in df_display.iterrows():
        with st.container():
            cols = st.columns([1, 2, 4, 2, 2, 2, 2, 2])
            
            # 순위
            with cols[0]:
                rank = idx + 1
                if rank <= 3:
                    medal = ["🥇", "🥈", "🥉"][rank-1]
                    st.markdown(f"### {medal}")
                else:
                    st.markdown(f"### #{rank}")
            
            # 썸네일
            with cols[1]:
                creative_id = row.get("creative_id")
                if creative_id:
                    thumb_url = get_thumbnail(creative_id, token)
                    if thumb_url:
                        st.image(thumb_url, width=100)
                    else:
                        st.caption("(이미지 없음)")
                else:
                    st.caption("(이미지 없음)")
            
            # 소재명 + 상태
            with cols[2]:
                status = row.get("ad_status", "")
                icon = status_icons.get(status, "")
                st.markdown(f"**{row.get('ad_name', '')[:50]}**")
                st.caption(f"{icon} {status}")
            
            # 노출/클릭
            with cols[3]:
                st.metric("노출", f"{row['노출']:,}")
                st.caption(f"클릭: {row['클릭']:,}")
            
            # CTR/CVR
            with cols[4]:
                st.metric("CTR", f"{row['CTR']:.2f}%")
                st.caption(f"CVR: {row['CVR']:.2f}%")
            
            # 비용
            with cols[5]:
                st.metric("비용", f"₩{row['비용']:,.0f}")
                st.caption(f"CPC: ₩{row['CPC']:,.0f}")
            
            # 전환
            with cols[6]:
                st.metric("전환", f"{row['전환']:,}")
            
            # 상세보기
            with cols[7]:
                with st.expander("상세"):
                    st.write(f"**Ad ID:** {row.get('ad_id', '')}")
                    st.write(f"**Creative ID:** {creative_id or 'N/A'}")
                    st.write(f"**CPM:** ₩{row.get('CPM', 0):,.0f}")
            
            st.divider()

else:
    # 초기 화면
    st.info("👈 왼쪽 사이드바에서 설정 후 **데이터 조회** 버튼을 클릭하세요.")
    
    with st.expander("💡 사용 방법"):
        st.markdown("""
        ### 1. API 인증 설정
        - **Access Token**: Meta Business Suite에서 발급
        - **Ad Account ID**: `act_` 로 시작하는 광고 계정 ID
        
        ### 2. 조회 기간 선택
        - 시작일/종료일 직접 선택
        - 또는 빠른 선택 버튼 (7일/30일/90일)
        
        ### 3. 필터 옵션
        - **광고 상태**: 운영중만 / 전체 (일시중지 포함)
        - **정렬 기준**: 비용, 노출, 클릭, 전환 등
        - **상위 N개**: 표시할 소재 개수
        
        ### 4. 결과 확인
        - 성과 요약 (총 노출/클릭/비용/전환)
        - 소재별 상세 데이터 + 썸네일
        - 엑셀 다운로드 (이미지 포함)
        """)
    
    with st.expander("🔑 Access Token 발급 방법"):
        st.markdown("""
        1. [Meta Business Suite](https://business.facebook.com/) 접속
        2. 설정 → 비즈니스 설정 → 시스템 사용자
        3. 토큰 생성 (ads_read 권한 필요)
        
        또는 [Graph API Explorer](https://developers.facebook.com/tools/explorer/)에서 임시 토큰 발급
        """)
