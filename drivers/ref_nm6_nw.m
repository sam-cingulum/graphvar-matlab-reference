function ref_nm6_nw(bctDir, gvDir, inFile, outDir)
% nm6 part nw: BCT 2019 modularity_und / modularity_dir after rng(seed) (Ci, Q, after = rand(1, 4)), a logged copy that
% records every split's eig result, and GraphVar's own ext/BCT copy (suffix -gv) for the graphs with at most 40 nodes.
[q, out, gvBCT] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'nw');
G = nm6_util('graphs', q);
for c = nm6_util('cellify', q.nw)
    c = c{1};
    g = G(c.graph);
    W = nm6_util('W', g);
    fn = 'modularity_und';
    if c.dir, fn = 'modularity_dir'; end
    nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));

    rec = nm6_util('newrec', c.case, 'nw');
    rec.graph = c.graph; rec.fn = fn; rec.seed = c.seed;
    rec.notes.which = nm6_util('clean', which(fn), bctDir, gvDir);
    nm6_util('warn0');
    ok = false;
    try
        rng(c.seed, 'twister');
        [Ci, Q] = feval(fn, W);
        after = rand(1, 4);
        rec.outputs.Ci = Ci; rec.outputs.Q = Q; rec.outputs.after = after;
        ok = true;
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    if ok
        try
            rng(c.seed, 'twister');
            nm6_log('reset');
            if c.dir
                [Cit, Qt] = nm6_dir_logged(W);
            else
                [Cit, Qt] = nm6_und_logged(W);
            end
            tr = nm6_log('get');
            f = fieldnames(tr);
            for i = 1:numel(f), rec.outputs.(f{i}) = tr.(f{i}); end
            rec.outputs.Cit = Cit; rec.outputs.Qt = Qt;
            rec.notes.same_as_bct = double(isequal(Ci, Cit) && isequaln(Q, Qt));
        catch err
            rec.notes.trace_error = nm6_util('err', err);
        end
    end
    nm6_emit(out, rec);

    if g.n <= 40
        addpath(gvBCT);
        rec = nm6_util('newrec', [c.case '-gv'], 'nwgv');
        rec.graph = c.graph; rec.fn = fn; rec.seed = c.seed;
        rec.notes.which = nm6_util('clean', which(fn), bctDir, gvDir);
        nm6_util('warn0');
        try
            rng(c.seed, 'twister');
            [Ci, Q] = feval(fn, W);
            rec.outputs.Ci = Ci; rec.outputs.Q = Q; rec.outputs.after = rand(1, 4);
        catch err
            rec.error = nm6_util('err', err);
        end
        rec = nm6_util('warn1', rec);
        rmpath(gvBCT);
        nm6_emit(out, rec);
    end
end
end
