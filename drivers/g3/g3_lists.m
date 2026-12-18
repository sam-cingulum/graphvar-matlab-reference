function names = g3_lists(fl, menu, refs, letter)
% G3 battery driver (P2-10 section 2, row "function list", and section 3.1 step 6; P2-11 section 3.2 field "menu" and section 3.4 field "items").
% One list of the four-cell function list. fl is what getFunctions(0) returns (a cell per list, columns label, function name, menu type);
% menu is the kit's menu table as a struct array (list, pos, id, fn, arm, cls); refs is a cell of the job's refs for this list (each a struct
% with list, pos, id; pos is the key, P2-11 section 3.4); letter is 'B' or 'W'. The refs come in the generator's scrambled order: they are
% sorted by pos here, because the GUI's list box returns the chosen entries in menu order (P2-10 section 2), and the function names are
% taken from getFunctions as the job path calls it. An empty cell is returned for an empty list (a type with an empty cell is not run).
% Refused (loudly, before MATLAB runs anything): a ref of the other list, a position outside the list, a position twice, a row of the kit's
% menu that is not run in MATLAB (arm X or a separator), and a kit function name that is not the one getFunctions gives at that position.
if strcmp(letter, 'B'), L = 1; else, L = 2; end
col = fl{L};
names = {};
if isempty(refs), return; end
pos = zeros(1, numel(refs));
for k = 1:numel(refs)
    r = refs{k};
    if ~strcmp(r.list, letter)
        error('g3:lists:list', 'ref %s:%d is in the %s list', r.list, r.pos, letter);
    end
    p = r.pos;
    if p ~= fix(p) || p < 1 || p > size(col, 1)
        error('g3:lists:pos', 'position %s:%g is outside the list (%d rows)', letter, p, size(col, 1));
    end
    i = find(strcmp({menu.list}, letter) & [menu.pos] == p, 1);
    if isempty(i)
        error('g3:lists:menu', 'no menu row %s:%d in the kit', letter, p);
    end
    if ~any(strcmp(menu(i).cls, {'executable', 'swp'}))
        error('g3:lists:cls', 'menu row %s:%d is %s (arm %s): MATLAB does not run it', letter, p, menu(i).cls, menu(i).arm);
    end
    if ~strcmp(col{p, 2}, menu(i).fn)
        error('g3:lists:fn', 'menu row %s:%d: getFunctions gives %s, the kit says %s', letter, p, col{p, 2}, menu(i).fn);
    end
    pos(k) = p;
end
if numel(unique(pos)) ~= numel(pos)
    error('g3:lists:duplicate', 'a position is listed twice in the %s list', letter);
end
pos = sort(pos);
names = col(pos, 2);
end
