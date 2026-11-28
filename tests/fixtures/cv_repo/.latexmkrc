# Lets CVs inside applications/<job>/ find resume.cls in the project root (Overleaf uses latexmk).
use Cwd;
ensure_path('TEXINPUTS', getcwd() . '//');
