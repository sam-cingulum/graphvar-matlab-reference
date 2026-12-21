function [labels2, idx] = p208_select(labels, inSheet)
%P208_SELECT  Arm-E group selection of a two-group (GC2) job: the engine's
%   rule, used as the arm-E reference of P2-08 run 4 (part sel4, and npe4).
%
%   [labels2, idx] = p208_select(labels, inSheet)
%
%   labels   cell array (1-by-nSub or nSub-by-1) of the job's subject labels
%            as char row vectors, by file position: labels{k} is the label of
%            the k-th subject of the job in file order. Entries of subjects
%            without a sheet row are ignored (any value).
%   inSheet  logical or 0/1 vector of nSub: inSheet(k) is true when the k-th
%            subject has a row in the sheet. A subject without a row has no
%            label.
%
%   labels2  1-by-2 cell: the two distinct labels of the in-sheet subjects,
%            sorted by character code (group 1, group 2).
%   idx      1-by-2 cell: idx{g} is a 1-by-m row of doubles, the file
%            positions (ascending) of the in-sheet subjects whose label EQUALS
%            labels2{g} (exact match). A subject without a sheet row is in
%            neither group.
%
%   Errors:
%   GV:group:moreThanTwoLabels  the in-sheet subjects carry more than two
%            distinct labels. Message:
%            'The group column has more than two labels: <labels>. A two-group job takes exactly two labels'
%            The identifier and the fixed words before and after <labels> are
%            the spec's (R20, R23). <labels> = the sorted distinct labels
%            joined by ', ': a harness choice, not pinned (R23).
%   P208:select:fewerThanTwoLabels  the in-sheet subjects carry fewer than two
%            distinct labels. HARNESS-ONLY, UNRULED and UNSCORED (R36): the
%            spec has no engine rule for it (P2-08 v0.4.3 sec. 11.4); no run-4
%            job reaches it.
%   P208:select:badInput  the inputs are malformed (harness-only).
%   Both GV:group:moreThanTwoLabels and P208:select:fewerThanTwoLabels are
%   raised in this function's own body, so the top frame is p208_select
%   (R35; the trial's TRIAL_EXPECT takes the line from the first trial).
%
%   Pure function (R35): no globals, no persistent state, no file I/O, no
%   random numbers. The run-4 harness hook converts the kit's omit list into
%   inSheet, calls this before call_group (before any computation of the job,
%   R17), and stores the result in P208.sel itself.
%
%   SOURCES (and nothing else): P2-08 spec v0.4.3 sec. 9.1, the paragraph
%   "Group selection (GC2; B4, B7; R22, R29, R30)", sec. 0.3 (third check and
%   its message), sec. 11.4 (R36); DEVIATIONS.md rows 74 (B4: map each group's
%   subjects back to their file positions) and 76 (B7: exact label match;
%   more than two distinct labels refused with GV:group:moreThanTwoLabels).
%   Lead rulings R23, R30, R35, R36 (21 Dec 2026).
%   AUTHOR: @nim-spec-p208-15, clean-room GraphVar spec writer, 21 Dec 2026,
%   for Sam Ginsberg's CPM campaign. Written new from the spec's words. No
%   GraphVar or BCT code was read for it, and none is copied or paraphrased.
%
%   Not done here (by the spec): the per-subject routine is unchanged, every
%   subject of the job, labelled or not, runs its helper in file order and
%   takes its k' (R29); the sheet column's lookup from the field name is not
%   ruled (R31) and is the hook's business; only the job's own subjects are
%   passed in, so sheet rows of subjects outside the job are never counted
%   (R30).
%
%   HAND-WORKED CASES (run 4 sel4, design sec. 6.1; labels in file order,
%   omit = file positions without a sheet row; nSub 12 in each):
%   case                 labels           omit     labels2     idx{1}          idx{2}
%   r4-sel-miss-L        A x6, B x6       [3 8]    {A, B}      [1 2 4 5 6]     [7 9 10 11 12]
%   r4-sel-miss-N        A x6, B x6       [5]      {A, B}      [1 2 3 4 6]     [7 8 9 10 11 12]
%   r4-sel-prefix-L      A x6, AB x6      none     {A, AB}     [1 2 3 4 5 6]   [7 8 9 10 11 12]
%   r4-sel-prefix-N      B x4, BA x8      none     {B, BA}     [1 2 3 4]       [5 6 7 8 9 10 11 12]
%   r4-sel-missprefix-L  A x6, AB x6      [2 11]   {A, AB}     [1 3 4 5 6]     [7 8 9 10 12]
%   r4-sel-three-L       A x4, B x4, C x4 none     error GV:group:moreThanTwoLabels,
%       message 'The group column has more than two labels: A, B, C. A two-group job takes exactly two labels'
%   r4-sel-three-N       A x5, B x5, AB x2 none    error GV:group:moreThanTwoLabels,
%       message 'The group column has more than two labels: A, AB, B. A two-group job takes exactly two labels'
%   Extra checks (not run-4 jobs):
%   {A, A, B, C}, omit [4]  -> {A, B}, idx {[1 2], [3]}   (R30: C has no row)
%   {A, A, A},    omit none -> error P208:select:fewerThanTwoLabels (R36)
%   {B, A, B, A}, omit none -> {A, B}, idx {[2 4], [1 3]} (order is by label)

% ---- input checks (harness-only) ----
if ~iscell(labels)
    error('P208:select:badInput', 'p208_select: labels must be a cell array');
end
nSub = numel(labels);
if numel(inSheet) ~= nSub
    error('P208:select:badInput', ...
        'p208_select: labels has %d entries but inSheet has %d', nSub, numel(inSheet));
end
inSheet = reshape(logical(inSheet), 1, nSub);
labels = reshape(labels, 1, nSub);
for k = find(inSheet)
    if ~(ischar(labels{k}) && (isrow(labels{k}) || isempty(labels{k})))
        error('P208:select:badInput', ...
            'p208_select: the label of subject %d is not a character row vector', k);
    end
end

% ---- distinct labels of the in-sheet subjects, sorted by character code ----
distinct = {};
for k = find(inSheet)
    if ~any(strcmp(distinct, labels{k}))
        distinct{end + 1} = labels{k}; %#ok<AGROW>
    end
end
distinct = sort(distinct);

% ---- more than two: refuse (B7, DEVIATIONS 76; third check of sec. 0.3) ----
if numel(distinct) > 2
    error('GV:group:moreThanTwoLabels', ...
        'The group column has more than two labels: %s. A two-group job takes exactly two labels', ...
        strjoin(distinct, ', '));
end
if numel(distinct) < 2
    error('P208:select:fewerThanTwoLabels', ...
        'p208_select: the in-sheet subjects carry %d distinct label(s); engine rule unruled (R36), harness-only, unscored', ...
        numel(distinct));
end

% ---- the two groups: exact match, file positions (B4, B7) ----
labels2 = distinct(1:2);
idx = cell(1, 2);
for g = 1:2
    member = false(1, nSub);
    for k = find(inSheet)
        member(k) = strcmp(labels{k}, labels2{g});
    end
    idx{g} = find(member);
end
end
