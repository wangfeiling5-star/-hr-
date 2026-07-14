from pathlib import Path


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    resume_root = repo_root / "data" / "resumes"
    scripts_path = repo_root / "data" / "演示岗位需求脚本.md"
    allowed = {".pdf", ".doc", ".docx", ".txt"}
    files = sorted(path for path in resume_root.rglob("*") if path.is_file() and path.suffix.lower() in allowed)
    script_text = scripts_path.read_text(encoding="utf-8")
    script_count = script_text.count("### 主问题")
    print(f"resume_files={len(files)}")
    print(f"demo_scripts={script_count}")
    print(f"resume_root={resume_root}")
    print(f"scripts={scripts_path}")
    if len(files) < 30:
        raise SystemExit("not_enough_resumes")
    if script_count < 3:
        raise SystemExit("not_enough_demo_scripts")
    print("P0-1 ok")


if __name__ == "__main__":
    main()
