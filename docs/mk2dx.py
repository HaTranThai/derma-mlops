import argparse
import shutil
import subprocess
from pathlib import Path


def markdown_to_docx(
    input_file: str,
    output_file: str | None = None,
    reference_doc: str | None = None
):
    input_path = Path(input_file).resolve()

    if not input_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {input_path}")

    if input_path.suffix.lower() not in [".md", ".markdown"]:
        raise ValueError("File đầu vào phải là .md hoặc .markdown")

    # Nếu không truyền output thì tự tạo cùng tên .docx
    if output_file is None:
        output_path = input_path.with_suffix(".docx")
    else:
        output_path = Path(output_file).resolve()

    # Kiểm tra Pandoc
    pandoc = shutil.which("pandoc")

    if not pandoc:
        raise RuntimeError(
            "Không tìm thấy Pandoc.\n"
            "Hãy cài Pandoc rồi chạy lại.\n"
            "Download: https://pandoc.org/installing.html"
        )

    command = [
        pandoc,
        str(input_path),

        # GitHub Flavored Markdown
        "--from=gfm",

        # Xuất DOCX
        "--to=docx",

        # Đường dẫn tìm ảnh tương đối trong markdown
        f"--resource-path={input_path.parent}",

        # Output
        "-o",
        str(output_path),
    ]

    # Có thể dùng file DOCX mẫu để giữ style/font/margin...
    if reference_doc:
        reference_path = Path(reference_doc).resolve()

        if not reference_path.exists():
            raise FileNotFoundError(
                f"Không tìm thấy reference DOCX: {reference_path}"
            )

        command.append(f"--reference-doc={reference_path}")

    print("Đang chuyển đổi...")
    print(f"Input : {input_path}")
    print(f"Output: {output_path}")

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Pandoc chuyển đổi thất bại:\n"
            + result.stderr
        )

    print("✓ Chuyển đổi thành công!")
    print(f"✓ File DOCX: {output_path}")

    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Chuyển Markdown sang Microsoft Word DOCX"
    )

    parser.add_argument(
        "input",
        help="Đường dẫn file Markdown"
    )

    parser.add_argument(
        "-o",
        "--output",
        help="Đường dẫn file DOCX đầu ra"
    )

    parser.add_argument(
        "--reference-doc",
        help="File DOCX mẫu dùng để lấy style/font/margin"
    )

    args = parser.parse_args()

    markdown_to_docx(
        input_file=args.input,
        output_file=args.output,
        reference_doc=args.reference_doc
    )
