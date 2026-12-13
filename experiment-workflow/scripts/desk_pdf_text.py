"""Read a bounded PDF text preview in an isolated process."""
import io
import sys


def main():
    sys.path.insert(0, sys.argv[1])
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read()))
    remaining = 100001
    for page in reader.pages:
        part = ((page.extract_text() or '') + '\n')[:remaining]
        sys.stdout.buffer.write(part.encode('utf8'))
        remaining -= len(part)
        if not remaining:
            break


if __name__ == '__main__':
    main()
