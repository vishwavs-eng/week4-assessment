from pathlib import Path

import pymupdf

PAGES = [
    (
        "Leave Policy\n\n"
        "Employees receive 12 days of casual leave every year.\n"
        "Employees receive 10 days of sick leave every year.\n"
        "Unused sick leave does not carry forward to the next year."
    ),
    (
        "Working Hours\n\n"
        "Office working hours are 9 AM to 6 PM, Monday to Friday.\n"
        "Employees may work from home on Monday and Friday."
    ),
]


def main() -> None:
    document = pymupdf.open()
    for text in PAGES:
        page = document.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text, fontsize=13)
    output = Path(__file__).with_name("policy.pdf")
    document.save(output)
    document.close()
    print(output)


if __name__ == "__main__":
    main()
