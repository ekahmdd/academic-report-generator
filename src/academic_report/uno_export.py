"""Run with LibreOffice's Python interpreter, not the application's Python.

Uses a private local pipe; no TCP listener or executable macros are needed.
"""
import sys
import time
from pathlib import Path
import uno
from com.sun.star.beans import PropertyValue


def properties(**values):
    result = []
    for key, value in values.items():
        prop = PropertyValue()
        prop.Name, prop.Value = key, value
        result.append(prop)
    return tuple(result)


def main():
    pipe, input_path, docx_path, pdf_path = sys.argv[1:]
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    deadline = time.monotonic() + 70
    while True:
        try:
            context = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
            break
        except Exception:
            if time.monotonic() > deadline:
                raise RuntimeError("LibreOffice UNO pipe tidak siap dalam 70 detik")
            time.sleep(0.2)
    desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
    document = None
    try:
        document = desktop.loadComponentFromURL(Path(input_path).as_uri(), "_blank", 0,
                                                properties(Hidden=True, ReadOnly=False, MacroExecutionMode=0, UpdateDocMode=3))
        if document is None:
            raise RuntimeError("DOCX tidak dapat dibuka")
        document.refresh()
        for _ in range(3):
            cursor = document.getCurrentController().getViewCursor()
            cursor.jumpToLastPage()
            indexes = document.getDocumentIndexes()
            for i in range(indexes.getCount()):
                indexes.getByIndex(i).update()
            document.getTextFields().refresh()
        document.storeAsURL(Path(docx_path).as_uri(), properties(FilterName="Office Open XML Text", Overwrite=True))
        document.storeToURL(Path(pdf_path).as_uri(), properties(FilterName="writer_pdf_Export", Overwrite=True))
    finally:
        if document:
            document.close(True)
        desktop.terminate()


if __name__ == "__main__":
    main()
