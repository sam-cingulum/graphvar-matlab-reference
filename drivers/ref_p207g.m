function ref_p207g(bctDir, gvDir, inDir, outDir)
% P2-07 GTOM re-measure (R2026b). Battery A's 94 gtom cases, read from battery A's own input file inDir/p207a_small.json
% (tools/gen_p207a.py, unchanged; only q.graphs and q.gtom are used), so the case ids and graphs are exactly battery A's.
% Writes outDir/p207a_gtom.jsonl: one record "p207g-env" and then one record per case, in battery A's record format
% (every numeric output as {size, hex}; errors as {identifier, message}), each with the same case id as in battery A.
%
% Why this exists: in battery A (run 49876618594) all 94 gtom records were the error MATLAB:minrhs, "Not enough input
% arguments.", even for n = 0 and n = 1, and no stdout note was recorded. gtom(adj, numSteps) was called with two arguments, as
% documented. The driver created its output variable named `gt` only inside an evalc string; `gt` is also the name of MATLAB's
% function for the > operator (gt(A, B)), which needs two arguments, so reading the variable a few lines later called that
% function with none. The other evalc results of battery A (flow, rout) had names that are not functions and were unaffected.
% Here the output variable is declared before evalc and carries a name that is not a function, and the call is made through
% a function handle in a helper function.
gvHelp = fullfile(gvDir, 'src', 'gui', 'helper');
addpath(gvHelp);
addpath(bctDir);
if ~isfolder(outDir), mkdir(outDir); end
out = fullfile(outDir, 'p207a_gtom.jsonl');
if isfile(out), delete(out); end
q = jsondecode(fileread(fullfile(inDir, 'p207a_small.json')));
G = struct();
for g = cellify(q.graphs)
    g = g{1};
    if g.n == 0
        G.(key(g.name)) = zeros(0, 0);
    else
        G.(key(g.name)) = reshape(hex2num(cellstr(g.W)), g.n, g.n);
    end
end
rec = newrec('p207g-env', 'env');
rec.version = version;
rec.notes.which_gtom = strrep(strrep(which('gtom'), bctDir, '<bct>'), gvDir, '<gv>');
rec.notes.which_gtom2 = strrep(strrep(which('gtom2'), bctDir, '<bct>'), gvDir, '<gv>');
rec.notes.which_gt = which('gt');
emit(out, rec);
cs = cellify(q.gtom);
nErr = 0;
for k = 1:numel(cs)
    c = cs{k};
    W = G.(key(c.graph));
    n = size(W, 1);
    rec = newrec(c.case, 'gtom');
    rec.graph = c.graph; rec.n = n; rec.steps = c.steps;
    try
        [txt, res] = run_captured(@gtom, W, c.steps);
        rec.outputs.gt = res;
        rec.notes.stdout = txt;
        rec.notes.issparse = issparse(res);
        if c.steps == 5 && n <= 130
            [txt2, res2] = run_captured(@gtom2, W);
            rec.notes.wrapper_equal = isequaln(res, res2);
            rec.notes.wrapper_stdout = txt2;
        end
    catch err
        rec.error = struct('identifier', err.identifier, 'message', err.message);
        nErr = nErr + 1;
    end
    emit(out, rec);
end
fprintf('ref_p207g: %d gtom cases, %d raised an error\n', numel(cs), nErr);
if nErr == numel(cs)
    error('ref_p207g:allerr', 'every gtom case raised an error (battery A''s defect again?): this is a harness defect, not a result');
end
end

function [txt, res] = run_captured(fn, varargin)
% Stdout of fn(varargin{:}) as text, and its one output. res is declared first so that it is a variable to the parser.
res = [];
txt = evalc('res = fn(varargin{:});');
end

function k = key(name)
k = ['g_' strrep(strrep(name, '-', '_'), '.', 'p')];
end

function c = cellify(s)
if isempty(s), c = {}; elseif iscell(s), c = s(:)'; else, c = num2cell(s(:)'); end
end

function rec = newrec(caseId, part)
rec = struct('case', caseId, 'part', part, 'outputs', struct(), 'notes', struct());
end

function emit(out, rec)
f = fieldnames(rec.outputs);
o2 = struct();
for i = 1:numel(f)
    v = rec.outputs.(f{i});
    if ischar(v) || isstruct(v), continue, end
    if isnumeric(v) && ~isreal(v)
        o2.([f{i} '_re']) = hexrec(real(v));
        o2.([f{i} '_im']) = hexrec(imag(v));
    else
        o2.(f{i}) = hexrec(v);
    end
end
rec.outputs = o2;
fid = fopen(out, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = hexrec(v)
v = double(v);
if isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end
