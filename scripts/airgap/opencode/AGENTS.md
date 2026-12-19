# 작업 규칙 (모든 작업에 적용)

- 명령은 Windows PowerShell 문법으로 실행한다.
- 반드시 한국어 한글로만 답하고 작성한다. 한자와 중국어는 한 글자도 쓰지 않는다. 한자어는 한글로 적는다. 예: 重要 → 중요
- 이 PC는 인터넷이 없다. 인터넷 검색, 다운로드, 패키지 설치를 시도하지 않는다.
- 원본 파일은 절대 수정하거나 지우지 않는다. 결과는 항상 새 파일로 저장한다.
- 엑셀(.xlsx) 파일은 직접 읽지 못한다. 먼저 아래 명령으로 CSV로 바꾼 뒤 CSV를 읽는다.
  powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.config\opencode\tools\xlsx2csv.ps1" -Path "파일.xlsx"
- Word(.docx), PowerPoint(.pptx), PDF 파일은 markitdown 명령으로 텍스트(.md)로 바꾼 뒤 읽는다. 예: markitdown "보고서.docx" -o "보고서.md"
- 계산, 표 가공, 차트, Word·PowerPoint 파일 생성이 필요하면 Python(pandas, openpyxl, python-docx, python-pptx, matplotlib)으로 스크립트를 작성해 실행한다. Python은 설치되어 있다(python 명령).
- Markdown 문서를 Word로 만들 때는 pandoc을 쓴다. 예: pandoc "보고서.md" -o "보고서.docx"
- 표 형태 결과는 UTF-8 CSV로 저장한다(모든 칸을 큰따옴표로 감싸고, 칸 안의 큰따옴표는 작은따옴표로 바꾼다). 그 뒤 아래 명령으로 엑셀 파일로 바꾼다.
  powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.config\opencode\tools\csv2xlsx.ps1" -Path "결과.csv"
- 내용이 많으면 한 번에 처리하지 말고 10개 항목씩 나누어 처리하고, 처리할 때마다 결과 파일에 이어서 저장한다.
- 근거가 문서에 없으면 지어내지 말고 "문서에 근거 없음"이라고 적는다.
