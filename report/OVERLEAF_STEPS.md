# Putting the report on Overleaf (about 5 minutes)

You need: a free Overleaf account (overleaf.com; sign in with your UCR email or Google).
File: `IEEE_report_overleaf.zip` (contains main.tex, references.bib and a figures/ folder with the figure PNGs). Overleaf already has the official IEEEtran template, so nothing else is needed.

1. Go to overleaf.com and sign in. Click **New Project** (top left, green button) > **Upload Project**.
2. Drag in `IEEE_report_overleaf.zip` (do not unzip it). Overleaf creates the project and opens it.
3. In the left file panel you should see: `main.tex`, `references.bib`, and a `figures` folder with the figure PNGs.
4. Click **Menu** (top left of the editor) and check: **Compiler = pdfLaTeX**, **Main document = main.tex**, TeX Live version 2023 or newer.
5. Click **Recompile** (green button). The first compile takes 20-40 seconds. The PDF appears on the right.
6. If the bibliography shows "[?]" or "undefined citations": click the small arrow next to Recompile > **Recompile from scratch**, then compile once more. (BibTeX needs two passes.)
7. Check these things in the PDF:
   - It is two-column IEEE style with the title across the top, the author block and the abstract.
   - Figures 1-7 appear (the wide ones span both columns at the top of a page).
   - The references list at the end has 10 entries and the in-text citations show as numbers.
   - Page count is about 6-7 (the course page gives no limit).
8. Add your details if you want them different: edit the `\author{...}` block at the top of `main.tex` (name, department, email).
9. When it looks right: **Download PDF** (the button above the preview). Submit that PDF on Canvas by **Dec 10**, with the code.
10. Optional: **Menu > Download > Source** gives a zip of everything, for your records.

If something fails:
- "File ... not found": a figure did not upload; re-upload the zip (the figures folder must be next to main.tex).
- "Missing $ inserted" or a similar error: copy the first red error line and send it to me.
- Fonts or spacing differ slightly from IEEE: do not worry, the IEEEtran class handles it.

Sections follow the course requirements: Introduction, Methodology, Results, Code Status and Resources Used, Conclusion, Future Directions.

Page count: the report is about 13 pages in a local stand-in build; the real IEEEtran layout may differ. If the course has a page limit, check the compiled length on Overleaf first; the easiest cuts are the sensitivity/baseline paragraphs and the appendix-style figures (Fig. on actions, step breakdown).
