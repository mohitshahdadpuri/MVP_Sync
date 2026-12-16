from mvpsync.cli import main
from mvpsync.portfolio import discover_projects


def test_discovers_every_android_app_type(portfolio):
    found = {p.name: p for p in discover_projects(portfolio)}
    assert set(found) == {"xml-notes", "compose-shop", "rn-delivery",
                          "flutter-wallet", "capacitor-news"}


def test_wrapper_projects_point_at_their_android_folder(portfolio):
    found = {p.name: p for p in discover_projects(portfolio)}
    assert found["rn-delivery"].android_root.name == "android"
    assert found["flutter-wallet"].android_root.name == "android"
    assert found["xml-notes"].android_root == found["xml-notes"].root


def test_plain_gradle_build_is_not_android(portfolio):
    assert "plain-java-lib" not in {p.name for p in discover_projects(portfolio)}


def test_single_app_folder_is_its_own_portfolio(app):
    found = discover_projects(app("rn-delivery"))
    assert [p.name for p in found] == ["rn-delivery"]


def test_pointing_at_android_subfolder_still_names_the_app(app):
    found = discover_projects(app("flutter-wallet") / "android")
    assert [p.name for p in found] == ["flutter-wallet"]


def test_cli_scan_lists_projects(portfolio, capsys):
    assert main(["scan", str(portfolio)]) == 0
    out = capsys.readouterr().out
    assert "Found 5 Android project(s)" in out


def test_cli_scan_empty_folder(tmp_path, capsys):
    assert main(["scan", str(tmp_path)]) == 1
    assert "No Android projects found" in capsys.readouterr().out


def test_cli_rejects_missing_folder(tmp_path):
    assert main(["scan", str(tmp_path / "nope")]) == 2


def test_cli_scan_shows_target_and_type(portfolio, capsys):
    main(["scan", str(portfolio)])
    out = capsys.readouterr().out
    assert "xml-notes  [XML views]" in out
    assert "target SDK: 34  (needs 37)" in out
