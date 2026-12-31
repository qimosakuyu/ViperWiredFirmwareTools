"""Pure-stdlib regression tests for no-overwrite firmware artifact creation."""
from pathlib import Path
import tempfile

import build_viper0078_unlock as builder


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        output = Path(td) / "existing.exe"
        sentinel = b"preserve-this-existing-artifact"
        output.write_bytes(sentinel)
        try:
            builder.build_sfx(Path(td) / "missing-official.exe", output, None, "1.99.00")
        except FileExistsError:
            pass
        else:
            raise AssertionError("builder must refuse an existing output path")
        assert output.read_bytes() == sentinel, "existing output was modified"
    print("PASS output no-overwrite guard (existing artifact preserved)")


if __name__ == "__main__":
    main()
