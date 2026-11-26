from app.chat import Message, members, parse_chat

KAKAO = """--------------- 2026년 12월 1일 화요일 ---------------
[김민수] [오후 3:12] 제가 내일까지 자료조사 해올게요
[이서연] [오후 3:13] 그럼 저는 금요일까지 PPT 만들게요
[김민수] [오후 3:14] 좋아요
두 줄짜리 메시지의 둘째 줄
"""


def test_parses_kakao_export_and_skips_date_banner():
    msgs = parse_chat(KAKAO)
    assert msgs[0] == Message("김민수", "제가 내일까지 자료조사 해올게요")
    assert msgs[1] == Message("이서연", "그럼 저는 금요일까지 PPT 만들게요")
    assert len(msgs) == 3


def test_continuation_line_is_appended_to_previous_message():
    msgs = parse_chat(KAKAO)
    assert msgs[2].text == "좋아요\n두 줄짜리 메시지의 둘째 줄"


def test_parses_colon_and_bracket_formats():
    msgs = parse_chat("박지훈: 대본은 제가 쓸게요\n[최유나] 발표는 제가 할게요")
    assert msgs == [Message("박지훈", "대본은 제가 쓸게요"), Message("최유나", "발표는 제가 할게요")]


def test_url_with_colon_is_not_a_speaker():
    msgs = parse_chat("박지훈: 자료 링크\nhttps://example.com/a")
    assert msgs == [Message("박지훈", "자료 링크\nhttps://example.com/a")]


def test_members_are_unique_in_order_of_first_appearance():
    assert members(parse_chat(KAKAO)) == ["김민수", "이서연"]


def test_empty_input_gives_no_messages():
    assert parse_chat("") == []
    assert parse_chat("   \n\n") == []
