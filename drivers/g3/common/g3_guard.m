function r = g3_guard(name, W, out, isEmpty)
% G3 battery (P2-11 section 4.3 items 2 and 7, and section 3.6 item 4; H3). Follows the spec wording only.
% One argument: the guard. True only when the immediate caller of the wrapper called name is CalcVars (the frame after the wrapper's own in
% dbstack). Any other caller (another BCT or GraphVar function that uses the name, the small-worldness helpers, the harness) gets false and
% the call is counted in P210.guard_passed, not logged.
% Four arguments: the log. One entry of kind 'item-e' per evaluation the guard let through: name, list, pos, input size and digest, output
% digest. list and pos come from P210.cur (a struct with fields list and pos) when the driver has set it, else '' and -1 (the driver or the
% scorer then attributes the entry by the job's item order). isEmpty marks a call on an empty matrix that was passed through (the entry
% stays in the log with empty = true). P210.item_e counts the NON-EMPTY entries per wrapper name (P2-11 section 3.6 item 4; K8 of section 0
% reads it: an empty pass-through is no proof that the guard let a real call through); P210.item_e_empty counts the empty ones
% (lead ruling 3 of 18 Dec on bundle 1). The driver leaves P210.cur unset ('' and -1 in the log, lead ruling 4): the scorer attributes by input digest.
global P210
if ~isstruct(P210), P210 = struct(); end
if nargin == 1
    r = false;
    st = dbstack;
    for k = 1:numel(st) - 1
        if strcmp(st(k).name, name)
            c = st(k + 1).name;
            r = strcmp(c, 'CalcVars') || strncmp(c, 'CalcVars>', 9);
            break
        end
    end
    if ~r
        if ~isfield(P210, 'guard_passed'), P210.guard_passed = 0; end
        P210.guard_passed = P210.guard_passed + 1;
    end
    return
end
if ~isfield(P210, 'log'), P210.log = {}; end
if ~isfield(P210, 'item_e'), P210.item_e = struct(); end
list = '';
pos = -1;
if isfield(P210, 'cur') && isstruct(P210.cur) && isfield(P210.cur, 'list') && isfield(P210.cur, 'pos')
    list = P210.cur.list;
    pos = P210.cur.pos;
end
odig = [];
if isnumeric(out) && ~isempty(out), odig = p210_dig(out); end
e = struct('kind', 'item-e', 'name', name, 'list', list, 'pos', pos, 'empty', logical(isEmpty), 'k', 0, 'seed', -1, ...
    'sz', size(W), 'dig', p210_dig(W), 'odig', odig, 'after', [], 'err', '');
P210.log{end + 1} = e;
if ~isfield(P210, 'item_e_empty'), P210.item_e_empty = struct(); end
if isEmpty
    if ~isfield(P210.item_e_empty, name), P210.item_e_empty.(name) = 0; end
    P210.item_e_empty.(name) = P210.item_e_empty.(name) + 1;
else
    if ~isfield(P210.item_e, name), P210.item_e.(name) = 0; end
    P210.item_e.(name) = P210.item_e.(name) + 1;
end
r = true;
end
