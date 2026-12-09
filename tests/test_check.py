import contextlib
import importlib.util
import io
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check", ROOT / "skills" / "korean-writing" / "scripts" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def codes(text):
    return [f["code"] for f in check.check_style(text)]


def meaning(source, rewrite):
    return [f["code"] for f in check.check_meaning(source, rewrite)]


class StyleTest(unittest.TestCase):
    def test_natural_dev_text_has_no_findings(self):
        text = (
            "요청이 실패하면 캐시를 지웁니다.\n"
            "`useQuery` 의 `staleTime` 을 30초로 늘렸습니다.\n"
            "VPN으로 접속하면 사내 API 를 호출할 수 있습니다.\n"
            "이 화면은 컴포넌트 세 개로 이루어져 있습니다.\n"
            "선생님이 가르치는 방식과 빌드 시간이 걸리는 이유를 정리했습니다.\n"
        )
        self.assertEqual(codes(text), [])

    def test_translationese_candidates(self):
        self.assertIn("§1 ~를 필요로 하다", codes("이 작업은 승인을 필요로 합니다."))
        self.assertIn("§1 이중 피동", codes("결과가 화면에 보여진다."))
        self.assertIn("§1 ~에 의해 + 피동", codes("입력값은 서버에 의해 검증됩니다."))
        self.assertIn("§2-7 명사화 + 진행·수행", codes("commit 스킬로 커밋을 진행합니다."))
        self.assertIn("§2-7 ~이 이루어지다", codes("검증이 서버에서 이루어집니다."))
        self.assertIn("§1 무생물 사역", codes("기본값이 누락을 조용하게 만든 원인입니다."))

    def test_keep_cases_are_still_reported_as_candidates(self):
        # The script cannot tell a real route from translationese; the writer decides.
        self.assertIn("§1 ~를 통해", codes("VPN을 통해 접속합니다."))

    def test_cause_without_passive_is_not_flagged(self):
        self.assertNotIn("§1 ~에 의해 + 피동", codes("브라우저 정책에 의해 요청이 막힌 것으로 보입니다."))

    def test_code_is_ignored(self):
        text = "```\n결과가 보여진다 \u2014 a \u2014 b \u2014 c\n```\n`되어진다` 는 예시입니다.\n"
        self.assertEqual(codes(text), [])

    def test_nested_fences(self):
        text = "````\n```\n결과가 보여진다\n```\n````\n"
        self.assertEqual(codes(text), [])
        text = "~~~\n```\n~~~\n결과가 보여진다.\n"
        self.assertIn("§1 이중 피동", codes(text))

    def test_code_block_ends_paragraph(self):
        text = "**가** 설명입니다.\n```\ncode\n```\n**나** 설명입니다.\n"
        self.assertNotIn("§3-9 볼드", codes(text))

    def test_escape_in_code_is_not_broken_text(self):
        self.assertEqual(codes("```\nconst nbsp = \"\\u00a0\";\n```\n`\"\\u00a0\"` 를 씁니다.\n"), [])

    def test_dash_threshold(self):
        two = "A \u2014 B.\nC \u2014 D.\n"
        three = two + "E \u2014 F.\n"
        self.assertNotIn("§3-7 대시", codes(two))
        self.assertEqual(codes(three).count("§3-7 대시"), 3)

    def test_dash_in_table_is_ignored(self):
        self.assertEqual(codes("| a \u2014 b | c \u2014 d | e \u2014 f |\n"), [])

    def test_bold_per_paragraph_and_list_items(self):
        self.assertIn("§3-9 볼드", codes("**트리 셰이킹**이 되면 **번들 크기**가 줄어듭니다.\n"))
        items = "- **첫째.** 설명입니다.\n- **둘째.** 설명입니다.\n"
        self.assertNotIn("§3-9 볼드", codes(items))

    def test_negative_parallel_repeated(self):
        text = "A가 아니라 B입니다.\nC가 아니라 D입니다.\nE가 아니라 F입니다.\n"
        self.assertEqual(codes(text).count("§3-2 대구"), 3)
        self.assertNotIn("§3-2 대구", codes("A가 아니라 B입니다.\n"))

    def test_habit_verb_repeated_more_than_three_times(self):
        text = "목표를 잡고, 기준을 잡고, 초안을 잡고, 일정을 잡았습니다.\n"
        self.assertIn("§3-1 반복", codes(text))
        self.assertNotIn("§3-1 반복", codes("목표를 잡고 일정을 잡았습니다.\n"))

    def test_broken_characters(self):
        self.assertIn("깨진 문자 \\uXXXX 잔여", codes("\\ubaab\\uc774 들어갔다\n"))
        self.assertIn("깨진 문자 U+FFFD", codes("몫\uFFFD\n"))
        self.assertIn("깨진 문자 보이지 않는 문자", codes("배포\u200B완료\n"))

    def test_emoji(self):
        self.assertIn("§3-9 이모지", codes("\U0001F680 배포 완료\n"))

    def test_repeated_sentence(self):
        s = "캐시 키에 사용자 ID 를 넣어야 충돌이 나지 않습니다."
        self.assertIn("§3-10 같은 문장 반복", codes(s + "\n" + s + "\n"))


class MeaningTest(unittest.TestCase):
    def test_same_meaning_reworded_has_no_findings(self):
        src = "`retry` 는 3회까지만 시도해야 합니다. 원인은 타임아웃으로 보입니다."
        dst = "`retry` 는 3회까지만 시도해야 합니다. 원인은 타임아웃인 것 같습니다."
        self.assertEqual(meaning(src, dst), [])

    def test_dropped_hedge_and_number_and_identifier(self):
        src = "`retry` 는 3회까지만 시도할 수 있습니다. 원인은 타임아웃으로 보입니다."
        dst = "재시도는 여러 번 합니다. 원인은 타임아웃입니다."
        got = meaning(src, dst)
        for code in ("의미 숫자", "의미 백틱"):
            self.assertIn(code, got)
        # Loosening hedges for readability is allowed.
        self.assertNotIn("의미 추정", got)

    def test_dropped_negation(self):
        src = "이 값은 바꾸면 안 되고, 배포 전에 확인해야 합니다. 아직 원인을 찾지 못했습니다."
        dst = "이 값은 바꿀 수 있고, 배포 전에 확인합니다. 원인을 찾았습니다."
        self.assertIn("의미 부정", meaning(src, dst))

    def test_contrast_is_not_negation(self):
        src = "이번 변경은 기능 추가가 아니라 구조 정리입니다."
        dst = "이번 변경은 기능 추가보다 구조 정리에 가깝습니다."
        self.assertNotIn("의미 부정", meaning(src, dst))

    def test_dropped_conditional_negation(self):
        self.assertIn("의미 부정", meaning("값이 숫자가 아니라면 기본값을 씁니다.", "값이 문자열이면 기본값을 씁니다."))

    def test_quotes_and_urls(self):
        src = "문서는 https://example.com/a 에 있고 「저장」 버튼을 누릅니다."
        dst = "문서는 위키에 있고 저장 버튼을 누릅니다."
        got = meaning(src, dst)
        self.assertIn("의미 URL", got)
        self.assertIn("의미 인용", got)

    def test_number_formatting_is_tolerated(self):
        self.assertEqual(meaning("12,000건", "12000건"), [])


class CliTest(unittest.TestCase):
    def test_bom_is_ignored(self):
        import tempfile
        with tempfile.NamedTemporaryFile("wb", suffix=".md", delete=False) as f:
            f.write("\ufeff요청이 실패하면 캐시를 지웁니다.\n".encode("utf-8"))
        self.assertEqual(check.check_style(check.read_text(f.name)), [])
        pathlib.Path(f.name).unlink()

    def test_cli_runs_on_skill_files(self):
        for name in ("SKILL.md", "reference.md"):
            path = ROOT / "skills" / "korean-writing" / name
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main([str(path), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
