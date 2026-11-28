# KorQuAD trace cases (R7.2), matched to the HRM8K cases

Source: korquad_rbo21_qwen8-ax7-qwen8-qwen8.jsonl (sha256 bb440eb22f80...). One case per draft x final cell: the item with the lowest SHA-256 of its id.

## draft wrong -> final wrong (n = 205; case id 719)

- question: 이회창은 세종시 여론 설득 작업에 대해 어디의 민심을 바꾸려한다고 말했나?
- gold: ["비충청권"]
- passage: 2009년 12월 7일 불교방송 ‘김재원의 아침저널’에 나와 “4대강은 이 대통령 임기 중에 완성해 이명박 작품으로 만들려는 것이지만 세종시는 노무현 정권에서 여야가 합의해서 됐기 때문에 그렇게(MB 작품이 아니라고) 생각하고 있는 것 아닌가”라며 이같이 말하고 “그래서 지금 세종시에 돈 들이고 뭐 할게 아니라 4대강정비사업에 올인하려는 것”이라고 했다. 이어 이 총재는 “세종시 수정론에 찬성하는 많은 분들, 특히 지식인층에서 많이 있는데 이분들이 하나의 편견을 가지고 있다”며 “세종시는 다 노무현 말뚝이다, 그러기 때문에 노무현 말뚝을 뽑아야 한다는 편견이 있다”고 주장했다. 이명박 대통령이 ‘수도 이전 반대에서 상황이 바뀌니까 찬성으로 돌아섰다’고 자신을 비판하고 있는데 대해 “헌법재판소가 부처 일부를 이동하는 것은 수도 분할이 아니라고 말했는데 지금 이 대통령은 헌재의 의견을 깡그리 무시하고 수도 분할이란 말을 쓰고 있다”며 “이것은 전혀 내용을 모르거나 알면서 일부러 사실을 왜곡한 것”이라고 반박했다. 또한 언론에 대해“지금 방송은 물론이고 주요 신문 한 번 펴보라”며 “칼럼이나 수정론자들을 와이드 인터뷰해서 대서특필하고 있다. 언론이 각자의 방향은 가지고 있다 하더라도, 최소한 알 권리가 있는 국민에게 보도하는 과정에서는 공정하게 해야 한다”고 언론을 행태를 비판했다. 정부의 전방위 세종시 여론설득 작업에 대해 이 총재는 “비충청권의 민심을 바꾸어서 그것으로 (충청권을) 압박하겠다는 의도가 보인다”며 “자신들이 생각하는 것이 정말로 옳고 정당한 일이고 국가 백년대계를 위한 것이라면 당당하게 해야지, 그렇게 야바위꾼 동원하듯이 왜 그런 여론몰이를 하느냐”고 비난했다.

- trace: `{"step": "draft", "answer": "비충청권의 민심", "check": {"grounded": true, "short": true, "non_refusal": true, "llm": true}, "plan": "**답의 종류**: 장소  \n**단서 단어**: 세종시, 민심, 바꾸려한다", "checker_raw": ["{\"pass\": true, \"why\": \"본문에서 이회창 총재는 '정부의 전방위 세종시 여론설득 작업에 대해' '비충청권의 민심을 바꾸어서 그것으로 (충청권을) 압박하겠다는 의도가 보인다'고 말하고 있어 '비충청권의 민심'이 정답이다.\"}"]}`
- trace: `{"step": "stop", "reason": "all_pass"}`

## draft wrong -> final right (n = 24; case id 39)

- question: 윤상이 뮤직 테크놀로지학과에서 석사과정을 수학한 뉴욕의 대학원은?
- gold: ["NYU"]
- passage: 2008년 12월에는 후배들과 함께 과거 히트곡들을 다시 작업한 헌정앨범 격인 스페셜 앨범 《YOONSANG SONGBOOK：Play With Him!》을 발매했다. 2009년 1월 10일에는 경희대학교 평화의 전당에서 〈윤상 콘서트-Play with him〉이라는 타이틀로 후배 음악가들과 함께하는 공연을 개최했다. 영국에서 활동하고 있는 Kayip, 베를린에서 활동하고 있는 Superdrive와 함께 프로젝트 그룹 ‘모텟’을 결성, 공연을 통해 IDM/electronic 계열의 입지를 다졌다. 이 때 윤상은 Berklee College of Music Music Synthesis학과를 졸업하고 뉴욕 NYU(New York University)대학원 Music Technology학과에서 석사과정을 수학하였다.

- trace: `{"step": "draft", "answer": "New York University (NYU)", "check": {"grounded": false, "short": true, "non_refusal": true, "llm": false}, "plan": "**답의 종류**: 기관  \n**단서 단어**: 뉴욕, 대학원, 석사과정, 뮤직 테크놀로지학과", "checker_raw": []}`
- trace: `{"step": "revise1", "mode": "extract", "answer": "NYU", "check": {"grounded": true, "short": true, "non_refusal": true, "llm": true}, "checker_raw": ["{\"pass\": true, \"why\": \"본문에 따르면 윤상이 석사과정을 수학한 뉴욕의 대학원은 NYU(New York University)대학원 Music Technology학과입니다.\"}"], "accepted": true}`
- trace: `{"step": "stop", "reason": "all_pass"}`

## draft right -> final right (n = 671; case id 886)

- question: 정도전이 1395년 정총과 함께 편찬한 책의 이름은?
- gold: ["고려국사"]
- passage: 1395년 1월 정총(鄭摠) 등과 함께 《고려국사》(高麗國史)를 편찬하였다. 조선 창업에 성공한 정도전은 세자책봉에 이은 새나라 문물과 제도정비에 착수했다. 6월에는 국가의 통치규범인《조선경국전》, 중국과 우리나라의 역대 제왕들의 치적을 담은 《경제문감》,《경제문감별집》(經濟文鑑別集) 등의 편찬을 주도하여 새로운 치국의 대요와 관제 등 모든 제도와 문물의 기틀을 마련하였다. 또한 《경제문감》과 《경제문감별집》에는 정치제도·재상·대관(臺官)·간관(諫官)·부병제도·감사(監司) 등의 업무와 인사 행정 및 실무를 논하였다. 이어 국방력 강화와 고구려 고토수복을 위한 공병제도를 도입 군의 통수권을 국가에 귀속 시키기 위한 사병을 혁파하였다. 그러나 지나치게 급진적이고, 일방적인 정도전의 정책에 대해 태조는 그의 상소를 수용하는 것을 머뭇거렸고, 점차 반발하는 사람들이 늘어갔다.

- trace: `{"step": "draft", "answer": "고려국사", "check": {"grounded": true, "short": true, "non_refusal": true, "llm": true}, "plan": "**답의 종류**: 작품명  \n**단서 단어**: 정총, 1395년, 정도전", "checker_raw": ["{\"pass\": true, \"why\": \"본문에 따르면 1395년 정도전과 정총이 함께 편찬한 책은 《고려국사》이므로 정답이다.\"}"]}`
- trace: `{"step": "stop", "reason": "all_pass"}`
