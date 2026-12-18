function Q = p210_core_c7(W)
% C7 (menu "Louvain modularity algorithm (neg weights)- modularity Output - UND", GraphVar function modularity_louvain_QOut_und_sign),
% the engine's function (a ruled deviation).
% SOURCE OF THIS FILE (the only one): graphvar-spec/P2-06-communities.md section 3.3 (the QOut helpers bullet and the bullets on
% modularity_louvain_und_sign) and section 3.4 (row C7: "100 x the Louvain item of C6 in the engine"); graphvar-spec/P2-10-job-path.md
% section 4 ("Arm E functions": C7 is the mean of 100 signed-sibling Q values on one stream, outermost only); DEVIATIONS.md row 51
% (GraphVar's helper calls the unsigned K-based modularity_louvain_und; the engine calls the signed sibling modularity_louvain_und_sign
% instead, as modularity_finetune_QOut_und_sign does with its own signed function). Written from that wording and nothing else: no
% GraphVar or BCT file was open while it was written.
% What it computes, in the spec's words: 100 calls of modularity_louvain_und_sign(W) on ONE stream (no reseeding between the calls), the
% second output of each (Q, 1 x 1), then the PR8a sum of the 100 Q values divided by 100. GraphVar's function is called by its own name;
% when it is wrapped, the 100 inner calls are passed through unseeded because this call is the outermost one (P2-10 section 4).
q = zeros(100, 1);
for it = 1:100
    [~, q(it)] = modularity_louvain_und_sign(W);
end
Q = sum(q) / 100;
end
