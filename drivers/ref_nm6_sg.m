function ref_nm6_sg(bctDir, gvDir, inFile, outDir, part, sel)
% nm6 parts sg and risk: GraphVar's old signed Louvain and fine-tuning items, ext/BCT first on the path (BCT 2019 has no
% such functions). runs == 1: [Ci, Q] = fn(W) after rng(seed), after = rand(1, 4), then (part sg) the logged copy from the
% same seed. runs == 100: the QOut helper (the mean of 100 Q on one stream), Q = fn(W). Part risk: inputs that might never
% return; a 'begin' record comes first.
% Case selector (battery nm6b): with sel = K, only the K-th case of the part runs and its records go to nm6_<part><K>.jsonl,
% so that every risky case has its own workflow step, its own timeout and its own file. Without sel the part is unchanged.
if nargin < 5, part = 'sg'; end
selected = nargin >= 6 && ~isempty(sel);
file = part;
if selected, file = sprintf('%s%d', part, sel); end
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, file);
addpath(gvBCT);
G = nm6_util('graphs', q);
cases = nm6_util('cellify', q.(part));
if selected, cases = cases(sel); end
for c = cases
    c = c{1};
    g = G(c.graph);
    W = nm6_util('W', g);
    nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
    rec = nm6_util('newrec', c.case, part);
    rec.fn = c.fn; rec.graph = c.graph; rec.seed = c.seed; rec.runs = c.runs;
    rec.notes.which = nm6_util('clean', which(c.fn), bctDir, gvDir);
    nm6_util('warn0');
    ok = false;
    try
        rng(c.seed, 'twister');
        if c.runs == 1
            [Ci, Q] = feval(c.fn, W);
            rec.outputs.Ci = Ci; rec.outputs.Q = Q;
        else
            Q = feval(c.fn, W);
            rec.outputs.Q = Q;
        end
        rec.outputs.after = rand(1, 4);
        ok = true;
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    if ok && c.runs == 1 && (strcmp(part, 'sg') || strcmp(part, 'risk'))
        try
            rng(c.seed, 'twister');
            nm6_log('reset');
            if strcmp(c.fn, 'modularity_louvain_und_sign')
                [Cit, Qt] = nm6_lsign_logged(W);
            else
                [Cit, Qt] = nm6_ftune_logged(W);
            end
            after_t = rand(1, 4);
            tr = nm6_log('get');
            f = fieldnames(tr);
            for i = 1:numel(f), rec.outputs.(f{i}) = tr.(f{i}); end
            rec.outputs.Cit = Cit; rec.outputs.Qt = Qt; rec.outputs.after_t = after_t;
            rec.notes.same_as_real = double(isequal(Ci, Cit) && isequaln(Q, Qt) && isequal(rec.outputs.after, after_t));
        catch err
            rec.notes.trace_error = nm6_util('err', err);
        end
    end
    nm6_emit(out, rec);
end
rmpath(gvBCT);
end
