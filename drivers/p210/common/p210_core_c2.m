function M = p210_core_c2(W)
% C2 (menu "Community structure Louvain - affiliation Vector - UND", GraphVar function modularity_louvain_und), the engine's function.
% SOURCE OF THIS FILE (the only one): graphvar-spec/P2-06-communities.md section 2.5 ("Signed W (the engine, DEVIATIONS 41)") and section
% 3.1/3.4 (row C2: "community_louvain(W), gamma 1, negative_asym"); graphvar-spec/P2-10-job-path.md section 4 ("Arm E functions": C2 is BCT
% 2019 community_louvain with gamma 1, singleton start and negative_asym); DEVIATIONS.md row 41 (the engine uses community_louvain with
% the negative_asym objective for every call, instead of the old K-based function). Written from that wording and nothing else: no GraphVar
% or BCT file was open while it was written.
% What it computes, in the spec's words: ONE call of the BCT 2019 function community_louvain with the explicit arguments gamma = 1, an
% empty initial partition (singleton start) and the objective 'negative_asym'; the first output (the affiliation vector, n x 1) is the
% result. It draws from the stream only through that call (one randperm(n) per pass, P2-06 section 2.6); this file draws nothing itself.
% With four arguments the call is the "more than two arguments" branch of the H5 wrapper (P2-11 section 4.1, branch pass3), so it reaches
% BCT 2019's function unchanged whether or not the wrapper is on the path.
M = community_louvain(W, 1, [], 'negative_asym');
end
