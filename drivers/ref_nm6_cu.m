function ref_nm6_cu(bctDir, gvDir, inFile, outDir)
% nm6 part cu: consensus_und(D, tau, reps), BCT 2019 first on the path.
%   kind "runs": after rng(seed), k runs of community_louvain(W) are collected in a k x 1 cell (as GraphVar's helper does),
%     D = agreement(cell), D = D ./ k when norm, then C = consensus_und(D, tau, reps) on the same stream.
%   kind "dgraph": C = consensus_und(W, tau, reps) with the graph itself as D.
[q, out] = nm6_util('open', bctDir, gvDir, inFile, outDir, 'cu');
G = nm6_util('graphs', q);
for c = nm6_util('cellify', q.cu)
    c = c{1};
    g = G(c.graph);
    W = nm6_util('W', g);
    nm6_emit(out, nm6_util('newrec', [c.case '-begin'], 'begin'));
    rec = nm6_util('newrec', c.case, 'cu');
    rec.graph = c.graph; rec.kind = c.kind; rec.k = c.k; rec.norm = c.norm; rec.tau = c.tau; rec.reps = c.reps; rec.seed = c.seed;
    rec.notes.which_cu = nm6_util('clean', which('consensus_und'), bctDir, gvDir);
    rec.notes.which_cl = nm6_util('clean', which('community_louvain'), bctDir, gvDir);
    nm6_util('warn0');
    try
        rng(c.seed, 'twister');
        if strcmp(c.kind, 'runs')
            sum_c = cell(c.k, 1);
            for it = 1:c.k
                sum_c{it} = community_louvain(W);
            end
            D = agreement(sum_c);
            if c.norm, D = D ./ c.k; end
            rec.outputs.first = sum_c{1};
        else
            D = W;
        end
        rec.outputs.D = D;
        C = consensus_und(D, c.tau, c.reps);
        rec.outputs.C = C;
        rec.outputs.after = rand(1, 4);
    catch err
        rec.error = nm6_util('err', err);
    end
    rec = nm6_util('warn1', rec);
    nm6_emit(out, rec);
end
end
