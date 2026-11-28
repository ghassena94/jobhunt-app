% resume.cls — simple one-column resume class
% Based on the classic Trey Hunner resume.cls (rSection / rSubsection),
% cleaned up so \address lines print in the order they are written.
\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{resume}[2026/11/28 Resume class]

\DeclareOption*{\PassOptionsToClass{\CurrentOption}{article}}
\ProcessOptions\relax
\LoadClass[10pt,a4paper]{article}

\RequirePackage[parfill]{parskip}
\RequirePackage{array}
\RequirePackage{ifthen}

\pagestyle{empty}

% ---------- Header: name + address lines ----------
\def\@name{}
\def\name#1{\def\@name{#1}}

\newcount\@addrcount
\@addrcount=0
\def\address#1{%
  \global\advance\@addrcount by 1
  \expandafter\gdef\csname @addr\romannumeral\@addrcount\endcsname{#1}}

\def\addressSep{$\diamond$}
\def\printaddress#1{%
  \begingroup
    \def\\{\addressSep\ }%
    \centerline{#1}%
  \endgroup
  \par\addressskip}

\def\printname{%
  \begingroup
    \hfil{\MakeUppercase{\namesize\bfseries \@name}}\hfil
    \nameskip\break
  \endgroup}

\let\ori@document=\document
\renewcommand{\document}{%
  \ori@document
  \printname
  \@ifundefined{@addri}{}{\printaddress{\@addri}}%
  \@ifundefined{@addrii}{}{\printaddress{\@addrii}}%
  \@ifundefined{@addriii}{}{\printaddress{\@addriii}}%
  \@ifundefined{@addriv}{}{\printaddress{\@addriv}}}

% ---------- Sections ----------
% \begin{rSection}{Title}
\newenvironment{rSection}[1]{%
  \sectionskip
  \MakeUppercase{\bfseries #1}%
  \sectionlineskip
  \hrule
  \begin{list}{}{\setlength{\leftmargin}{1.5em}}
  \item[]
}{%
  \end{list}}

% \begin{rSubsection}{Left title}{Right (dates)}{Second line left}{Second line right}
\newenvironment{rSubsection}[4]{%
  {\bfseries #1} \hfill {#2}%
  \ifthenelse{\equal{#3#4}{}}{}{\\ {\em #3} \hfill {\em #4}}%
  \smallskip
  \begin{list}{$\cdot$}{\leftmargin=0em}
    \itemsep -0.5em \vspace{-0.5em}
}{%
  \end{list}
  \vspace{0.5em}}

% ---------- Spacing ----------
\def\namesize{\huge}
\def\addressskip{\smallskip}
\def\sectionlineskip{\medskip}
\def\nameskip{\bigskip}
\def\sectionskip{\medskip}
