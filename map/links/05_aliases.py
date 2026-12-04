"""동의어·검색어 (A 줄: '노드|동의어,동의어'). 같은 것을 부르는 다른 이름, 영어 이름, 흔한 줄임말이다.
검색할 때 함께 찾히고, 데이터베이스의 동의어 창에 나온다. 지도에 없는 노드 줄은 build.py가 건너뛴다.
자동화 파이프라인은 위키백과 넘겨주기 문서 이름을 모아 같은 형식으로 더한다.
"""
A = [
    # 인공지능·기계학습
    "기계학습|머신러닝,머신 러닝,machine learning,ML",
    "딥러닝|딥 러닝,심층 학습,deep learning",
    "인공지능#하위분야|AI,artificial intelligence",
    "인공 신경망|신경망,뉴럴 네트워크,neural network",
    "경사하강법|경사 하강법,gradient descent",
    "트랜스포머|transformer",
    "자연언어처리|자연어 처리,NLP",
    "강화 학습|강화학습,reinforcement learning,RL",
    "데이터 과학|데이터 사이언스,data science",
    "로지스틱 회귀|logistic regression",
    "최대가능도 추정|최대우도 추정,최대 가능도 추정,MLE,maximum likelihood",
    "베이즈 정리|베이즈 법칙,Bayes' theorem",
    "조건부 확률|conditional probability",
    "확률변수|확률 변수,random variable",
    "기댓값과 분산|기댓값,기대값,분산,expectation,variance",
    "정보 엔트로피|섀넌 엔트로피,entropy",
    # 선형대수
    "노름 (선형대수)|노름,Norm,norm,놈",
    "노름 (해석학)|노름,Norm,놈",
    "내적 (선형대수)|내적,inner product,dot product,점곱",
    "행렬 곱|행렬곱,행렬 곱셈,matrix multiplication",
    "행렬식|determinant,디터미넌트",
    "역행렬|inverse matrix",
    "고유벡터|고유 벡터",
    "특잇값 분해|특이값 분해,SVD,singular value decomposition",
    "선형변환|선형 변환,선형사상,linear transformation,linear map",
    "벡터공간 (선형대수)|벡터공간,벡터 공간,선형공간,vector space",
    "기저|basis",
    "대각화|diagonalization",
    "행렬의 랭크|랭크,계수",
    # 해석학·미적분
    "도함수|derivative,미분",
    "미분계수|순간변화율",
    "연쇄법칙|연쇄 법칙,합성함수의 미분,chain rule",
    "미적분의 기본정리|미적분학의 기본 정리,미적분의 기본 정리,fundamental theorem of calculus",
    "ε–δ 논법|엡실론-델타 논법,입실론 델타,epsilon-delta",
    "함수의 극한|극한,limit",
    "함수의 연속성|연속,연속성,continuity",
    "완비성공리|완비성 공리,최소상계 공리",
    "푸리에계수|푸리에 계수,Fourier coefficient",
    # 기타 학문 흔한 이름
    "열역학 제2법칙|열역학 제2 법칙,엔트로피 증가 법칙",
    "자연선택|자연 선택,natural selection",
    "기회비용|opportunity cost",
    "수요와 공급|수요 공급,supply and demand",
]
