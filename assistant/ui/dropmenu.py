"""What is worth doing with a file dropped on the window: a few buttons for its kind."""
from pathlib import PurePath

KINDS = {
    "picture": (".png .jpg .jpeg .webp .bmp .gif .tif .tiff .heic", [
        ("What is this?", "Look at this picture and tell me what it shows."), ("Solve what's in it", "Solve the question in the photo {f} step by step with solve_photo"),
        ("Read the text", "Read the text out of the picture {f} and give it to me"), ("Notes from handwriting", "Turn the handwriting in {f} into clean notes with handwriting_to_notes"),
        ("Make it smaller", "Make the picture {f} smaller to send, keep it looking good"), ("Turn into a PDF", "Turn the picture {f} into a PDF")]),
    "PDF": (".pdf", [
        ("Summarise it", "Summarise the document {f}: the main points first, then anything I must do or decide"), ("Study pack", "Make a study pack from {f}"),
        ("Quiz me on it", "Make a quiz page from {f}"), ("Test paper", "Make a test paper from {f}"), ("Turn into Word", "Turn {f} into a Word document"), ("Make it smaller", "Make the PDF {f} smaller")]),
    "document": (".docx .doc .odt .rtf .txt .md .pptx .ppt .html .htm .epub", [
        ("Summarise it", "Summarise the document {f}: the main points first, then anything I must do or decide"), ("Improve the writing", "Read {f} and tell me the five changes that would improve it most, with the new wording"),
        ("Quiz me on it", "Make a quiz page from {f}"), ("Mind map", "Make a mind map from {f}"), ("Turn into a PDF", "Turn {f} into a PDF")]),
    "table": (".csv .tsv .xlsx .xls .ods", [
        ("What does it say?", "Look at the table {f} and tell me what stands out, with the numbers"), ("Make a chart", "Make the most useful chart from {f}"),
        ("Find mistakes", "Check the table {f} for mistakes: gaps, repeats, odd values"), ("Clean it", "Clean up the table {f} into a new file")]),
    "recording": (".mp3 .wav .m4a .ogg .opus .flac .aac", [
        ("Write it down", "Write down what is said in {f}"), ("Main points", "Listen to {f} and give me the main points and anything I agreed to do"), ("Study pack", "Make a study pack from the recording {f}"), ("Cut the silence", "Cut the silence out of {f}")]),
    "video": (".mp4 .mkv .mov .webm .avi", [
        ("Add subtitles", "Make subtitles for the video {f}"), ("Main points", "Listen to the video {f} and give me the main points"), ("Make it smaller", "Make the video {f} smaller to send"), ("Only the sound", "Take the sound out of the video {f} as an mp3")]),
    "code": (".py .js .ts .tsx .jsx .java .c .cpp .cs .go .rs .php .rb .html .css .sql .sh .ps1 .json .yaml .yml", [
        ("Explain it", "Read {f} and explain what it does, simply"), ("Find bugs", "Read {f} and find real bugs, with the line and the fix"), ("Write tests", "Write tests for {f} in a new file next to it")]),
    "archive": (".zip .7z .rar .tar .gz", [("What's inside?", "List what is inside {f}"), ("Unpack it", "Unpack {f} into a new folder")]),
}
OTHER = [("What is this file?", "Tell me what kind of file {f} is and what opens it"), ("Is it safe?", "Check whether the file {f} is safe to open")]


def menu(name: str) -> tuple[str, list]:
    ext = PurePath(name).suffix.lower()
    for kind, (exts, does) in KINDS.items():
        if ext in exts.split():
            return kind, [list(x) for x in does]
    return "file", [list(x) for x in OTHER]
