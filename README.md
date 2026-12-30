# NYU MOTO

모터사이클 브랜드 공식 글과 영상을 한국어로 제공하는 정적 뉴스 피드입니다. 서비스 주소는 [GitHub Pages](https://nyunyu004.github.io/NYU_MOTO/)입니다.

## 로컬 실행

저장소 루트에서 `python -m http.server 8000 --directory site`을 실행한 뒤 `http://localhost:8000/`을 엽니다. 미리 수집한 실제 피드는 `site/data/feed.json`에 있습니다. KTM·두카티·BMW 공식 인스타그램(글로벌·한국) 게시물은 `site/data/instagram.json`에 별도로 저장되며, 피드 재생성 시에도 유지됩니다. 제목과 이미지는 외부 원문 또는 YouTube로 연결됩니다. 저장, 읽음과 화면 설정은 사용 중인 브라우저에 저장됩니다.

피드를 다시 생성하려면 Python 3.12에서 `python -m pip install -r requirements.txt` 및 `python scripts/collect.py --full --stats`를 실행합니다. 검사는 `python scripts/validate.py`로 실행합니다. Argos 모델은 최초 사용 시 로컬 캐시로 받아 CPU에서 번역합니다. 번역과 해당 상태를 함께 저장하고 변경되지 않은 문장은 보존합니다. `sources.json`과 설정의 출처별 상태에서 수집 대상을 확인할 수 있습니다. `seed-videos.json`에는 키 없이도 볼 수 있도록 공식 채널 원문으로 확인한 영상이 들어 있습니다.

## 운영

- GitHub Pages의 Source는 **GitHub Actions**입니다. 공개 저장소의 표준 러너와 Pages, 오프라인 번역 모델을 사용합니다.
- 공식 글과 API가 연결된 공식 영상은 매시 07, 17, 27, 37, 47, 57분을 목표로 수집합니다. 미디어와 영상 통계는 매시 27, 57분을 목표로 수집합니다. GitHub 예약 실행은 지연될 수 있습니다.
- 새 피드는 변경이 있을 때 Pages에 배포합니다. 수동 실행은 Actions의 **NYU MOTO 수집 및 Pages 배포**에서 시작합니다. 다음 실행은 게시된 스냅샷 및 Actions 캐시를 활용합니다.
- 자동 YouTube 신규 영상 및 재생시간, 조회수, 좋아요에는 [YouTube Data API 키](https://developers.google.com/youtube/v3/getting-started)가 필요합니다. Repository secret 이름은 `YOUTUBE_API_KEY`입니다. 표준 무료 할당량을 사용합니다. 미확보 수치는 화면에서 생략합니다. YouTube robots.txt 제한에 따라 Atom 피드는 폴링하지 않습니다.
- 자체 로그인·서버·데이터베이스는 없습니다. 실제 글과 영상의 권리는 각 출처에 있습니다. 외부 미디어, 링크 및 공식 원문에는 해당 서비스의 정책이 적용됩니다. [YouTube 서비스 약관](https://www.youtube.com/t/terms) · [Google 개인정보처리방침](https://www.google.com/policies/privacy/).
