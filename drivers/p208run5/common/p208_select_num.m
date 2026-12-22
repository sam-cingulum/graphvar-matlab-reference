function [g1, g2, v1, v2] = p208_select_num(labels, inSheet)
% P208_SELECT_NUM  The engine's two-group selection for a sheet column whose labels are all numeric.
%   Sources: P2-08 v0.4.5 section 4.2 B9 "Engine (v0.4.4; R19 extended by R59, R60, R63; DEVIATIONS 77)", section 9.1
%   "Group selection" and "Numeric labels (R63, R65)", R59, R60, R63, R65; DEVIATIONS rows 74, 76 and 77.
%   labels  : 1-by-nSub (or nSub-by-1) real doubles, the label of each subject of the job by its file position.
%   inSheet : logical, same size; true where the subject has a row in the sheet. A subject without a row has no label and
%             belongs to no group (section 9.1).
%   Labels compare as numbers, so -0 and 0 are one label (R63). The distinct labels sort in ascending numeric order; the smaller
%   is group 1 (R65). More than two distinct labels: refused with GV:group:moreThanTwoLabels (DEVIATIONS 76). A subject belongs
%   to a group if its label equals that group's value (exact match, DEVIATIONS 76). Each group is the row vector of its
%   subjects' file positions, ascending (DEVIATIONS 74). v1 and v2 are the groups' values (named by p208_label_name, R59, R60,
%   DEVIATIONS 77). NaN, Inf and fewer than two distinct labels are not ruled: they raise the harness-only P208:select:unruled.
if ~(isnumeric(labels) && isreal(labels))
    error('P208:select:notNumeric', 'p208_select_num takes real numeric labels');
end
labels = double(labels(:)');
inSheet = logical(inSheet(:)');
if numel(inSheet) ~= numel(labels)
    error('P208:select:size', 'p208_select_num: labels and inSheet differ in size');
end
pos = find(inSheet);
lab = labels(pos);
if any(isnan(lab)) || any(isinf(lab))
    error('P208:select:unruled', 'p208_select_num: NaN or Inf label (not ruled)');
end
vals = zeros(1, 0);
for i = 1:numel(lab)
    if ~any(vals == lab(i))
        vals(end + 1) = lab(i); %#ok<AGROW>
    end
end
vals = sort(vals, 'ascend');
if numel(vals) > 2
    names = cell(1, numel(vals));
    for i = 1:numel(vals)
        names{i} = p208_label_name(vals(i));
    end
    error('GV:group:moreThanTwoLabels', ...
        'The group column has more than two labels: %s. A two-group job takes exactly two labels', strjoin(names, ', '));
end
if numel(vals) < 2
    error('P208:select:unruled', 'p208_select_num: fewer than two distinct labels (R36, not ruled)');
end
v1 = vals(1);
v2 = vals(2);
g1 = pos(lab == v1);
g2 = pos(lab == v2);
end
