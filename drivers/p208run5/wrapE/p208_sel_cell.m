function [Ci, name] = p208_sel_cell(Ci, groups_label)
% P2-08 run 5, arm E: the engine's groups at the group step. drivers/p208r4/wrapE's p208_sel_cell plus the numeric-label mode of design
% P208-RUN5-DESIGN-2026-12-22.md section 3.3 ("The naming hook"), which is the only source of the new part. It selects stored values and
% names; it computes nothing. name is the label text the group's files get.
% Text-label job (P208.sel without values), as in run 4: the cell GraphVar passed is replaced by the stored per-subject partitions
% P208.subjC at the positions of the group whose label EQUALS groups_label, in the orientation of the cell passed; name is groups_label.
% P208.sel empty (arm-E GC1 and GC3): both are returned unchanged.
% Numeric-label job (P208.sel.values set by the driver from p208_select_num): the k-th group call of the job is group k of p208_select_num's
% ascending order, whatever groups_label is (it can be the same text for two labels); name is p208_label_name of the group's value, and
% P208.e_names{k} logs the pair (GraphVar's text as character codes). A third call stops with P208:wrapE:call.
% A position without a stored partition stops with P208:wrapE:subjC. Each use is logged in P208.selUsed.
global P208
name = groups_label;
if ~isfield(P208, 'sel') || isempty(P208.sel)
    return
end
if isfield(P208.sel, 'values')
    P208.e_calls = P208.e_calls + 1;
    g = P208.e_calls;
    if g > numel(P208.sel.values)
        error('P208:wrapE:call', 'p208_sel_cell: group call %d of a numeric-label job with %d groups', g, numel(P208.sel.values));
    end
    name = p208_label_name(P208.sel.values(g));
    codes = [];
    if ischar(groups_label), codes = double(groups_label(:)'); end
    P208.e_names{g} = struct('group', g, 'name', name, 'gv_class', class(groups_label), 'gv_codes', codes);
else
    g = find(strcmp(P208.sel.labels, groups_label));
    if numel(g) ~= 1
        error('P208:wrapE:label', 'p208_sel_cell: the group label passed (%s) is not exactly one of the selected labels', groups_label);
    end
end
pos = P208.sel.idx{g};
if isempty(pos) || max(pos) > numel(P208.subjC)
    error('P208:wrapE:subjC', 'p208_sel_cell: group %d needs positions up to %d, but %d per-subject partitions were stored', g, max([pos 0]), ...
        numel(P208.subjC));
end
passed = numel(Ci);
col = size(Ci, 1) > 1 && size(Ci, 2) == 1;
Ci = P208.subjC(pos);
if col
    Ci = Ci(:);
else
    Ci = reshape(Ci, 1, []);
end
P208.selUsed{end + 1} = struct('label', name, 'group', g, 'positions', pos, 'passed', passed, 'stored', numel(P208.subjC));
end
