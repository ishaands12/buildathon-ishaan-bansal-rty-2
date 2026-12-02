import json
import os
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright


@pytest.fixture
def dashboard(tmp_path):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "dashboard.server:app",
        "--host", "127.0.0.1", "--port", str(port),
    ], env={**os.environ, "DRIZZY_NOTES_DIR": str(tmp_path), "DRIZZY_DATA_DIR": str(tmp_path)})
    try:
        for _ in range(40):
            try:
                with urlopen(address + "/api/games", timeout=1) as response:
                    assert response.status == 200
                    break
            except URLError:
                if process.poll() is not None:
                    pytest.fail("Dashboard server exited")
                time.sleep(0.15)
        else:
            pytest.fail("Dashboard did not start")
        yield address
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_live_board_and_red_errors(dashboard):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(dashboard + "/play")
        expect(page.locator("#status")).to_have_text("Connected")
        expect(page.locator("#game option")).to_have_count(5)
        page.locator("#proof").click()
        error = page.locator('[data-kind="ERROR"]').first
        expect(error).to_contain_text("ILLEGAL_MOVE")
        assert error.locator(".kind").evaluate("element => getComputedStyle(element).color") == "rgb(255, 135, 135)"
        expect(page.locator("#board .tile")).to_have_count(16)
        expect(page.locator("#moves")).not_to_have_text("0")
        before = page.locator("#board").inner_text()
        page.wait_for_function(
            "before => document.querySelector('#board').innerText !== before", arg=before
        )
        page.wait_for_function("document.querySelector('#feed').scrollTop > 0")
        recovery = page.locator('[data-kind="RECOVERY"]').first
        expect(recovery).to_contain_text("successfully")
        expect(page.locator("#incident a")).to_have_count(3)
        expect(page.locator("#incident")).to_contain_text("Memory · strategy updated")
        href = page.locator("#incident a").first.get_attribute("href")
        expect(page.locator(href)).to_have_attribute("data-kind", "ERROR")
        expect(page.locator(href + " a").last).to_have_attribute("href", "#" + recovery.get_attribute("id"))
        expect(page.locator("#thread")).to_contain_text("Guardrails")
        expect(page.locator("#thread")).to_contain_text("Coach")
        assert page.locator('[data-kind="ERROR"] time').first.get_attribute("datetime").endswith("+00:00")
        logs = page.get_by_role("heading", name="Component logs").bounding_box()
        chat = page.get_by_role("heading", name="Cross-chat").bounding_box()
        assert chat["x"] > logs["x"] and abs(chat["y"] - logs["y"]) < 10
        filters = page.get_by_role("group", name="Filter component logs")
        filters.get_by_role("button", name="Verifier").click()
        expect(page.locator('[data-kind="MOVE_VERIFIED"]').first).to_be_visible()
        expect(recovery).to_be_hidden()
        page.locator("#thread li").filter(has_text="Coach").first.get_by_role("link").click()
        expect(recovery).to_have_class("event focused")
        expect(filters.get_by_role("button", name="All")).to_have_attribute("aria-pressed", "true")
        page.get_by_role("combobox", name="Log severity").select_option("error")
        expect(page.locator('[data-kind="ERROR"]').first).to_be_visible()
        expect(recovery).to_be_hidden()
        page.get_by_role("searchbox", name="Search component logs").fill("signal does not exist")
        expect(page.locator('[data-kind="ERROR"]').first).to_be_hidden()
        browser.close()


def test_live_wordle_rows(dashboard):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(dashboard + "/play")
        expect(page.locator("#status")).to_have_text("Connected")
        page.locator("#game").select_option("wordle")
        page.locator("#start").click()
        expect(page.locator("#board .letter")).to_have_count(30)
        expect(page.locator('#board .letter[data-mark="green"]').first).to_be_visible()
        expect(page.locator("#status")).to_have_text("Finished")
        expect(page.locator("#board-title")).to_contain_text("0 candidates left")
        browser.close()


def test_player_can_stop_local_run(dashboard):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(dashboard + "/play")
        expect(page.locator("#game option")).to_have_count(5)
        page.locator("#start").click()
        expect(page.locator("#status")).to_have_text("Playing")
        page.locator("#stop").click()
        expect(page.locator("#status")).to_have_text("Stopped")
        expect(page.locator('[data-kind="RUN_END"]')).to_contain_text("Stopped by user")
        browser.close()


def test_build_replay_and_cross_chat_via_qm_client(dashboard):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(dashboard + "/play")
        expect(page.locator("#game option")).to_have_count(5)
        page.get_by_text("Quest Studio", exact=True).click()
        page.locator("#load-blueprint").click()
        expect(page.locator("#blueprint")).not_to_have_value("")
        blueprint = json.loads(page.locator("#blueprint").input_value())
        blueprint["title"] = "Test remix"
        page.locator("#blueprint").fill(json.dumps(blueprint))
        page.locator("#test-quest").click()
        expect(page.locator("#status")).to_have_text("Finished")
        expect(page.locator("#board-title")).to_contain_text("Test remix")
        expect(page.locator("#run-history option")).to_have_count(2)
        run_id = page.locator("#run-history").input_value()
        replay = page.request.get(dashboard + "/api/v1/runs/" + run_id).json()
        assert replay["events"][-1]["state"]["won"] is True
        event_id = replay["events"][-1]["id"]
        output = subprocess.check_output([
            sys.executable, "integrations/qm/sandbox/tools/drizzy/drizzy",
            "say", run_id, "Checked quest objectives.", str(event_id),
        ], env={**os.environ, "DRIZZY_BASE_URL": dashboard})
        assert json.loads(output)["event_id"] == event_id
        expect(page.locator("#thread")).to_contain_text("Checked quest objectives.", timeout=7000)
        page.goto(dashboard + "/play?run=" + run_id)
        expect(page.locator("#trace-mode")).to_have_text("Saved trace")
        expect(page.locator("#thread")).to_contain_text("Checked quest objectives.")
        page.locator("#thread li").filter(has_text="Checked quest objectives.").get_by_role("link").click()
        expect(page.locator("#event-" + str(event_id))).to_have_class("event focused")
        page.get_by_text("Quest Studio", exact=True).click()
        page.locator("#remix-quest").click()
        expect(page.locator("#blueprint")).to_have_value(json.dumps(blueprint, indent=2))
        page.locator("#replay-link").click()
        expect(page.locator("#status")).to_contain_text("quest · frame")
        browser.close()


def test_learning_records_seeded_comparison_after_the_play_loop(dashboard):
    with sync_playwright() as playwright:
        client = playwright.request.new_context(base_url=dashboard)
        response = client.post("/api/v1/runs", data={"game": "2048", "delay": 0})
        assert response.ok
        for _ in range(50):
            policy = client.get("/api/v1/policies/2048").json()
            if policy["trials"]:
                break
            time.sleep(0.1)
        trial = policy["trials"][0]
        assert len(trial["pairs"]) == 3
        assert all(pair["candidate"]["rejected"] == 0 for pair in trial["pairs"])
        assert policy["weight"] == (trial["candidate"] if trial["promoted"] else trial["against"])
        run_id = response.json()["id"]
        run = client.get("/api/v1/runs/" + run_id).json()
        by_id = {event["id"]: event for event in run["events"]}
        assert trial["source_run"] == run_id and all(event_id in by_id for event_id in trial["event_ids"])
        decision = next(event for event in run["events"] if event["type"] == "POLICY_DECISION")
        assert decision["related_ids"] == trial["event_ids"]
        assert any(item["event_id"] == decision["id"]
                   for item in client.get("/api/v1/runs/" + run_id + "/messages").json())
