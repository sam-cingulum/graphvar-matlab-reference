function Q = p210_core_c9(W)
% C9 (menu modularity_finetune_QOut_und_sign), the engine's function (DEVIATIONS 50).
% SOURCE OF THIS FILE (the only one): graphvar-spec/P2-06-communities.md section 3.3 ("The four old signed items", the bullets on the
% weights, on modularity_finetune_und_sign and on the QOut helpers) and DEVIATIONS.md row 50; the objective is the published signed
% modularity (Rubinov and Sporns 2011, Neuroimage 56:2068-2079, the "asymmetric" form with the weights split into positive and negative
% parts). It is written from that wording and from nothing else: no GraphVar or BCT file was open while it was written, and no BCT or
% GraphVar function is called here, so one evaluation is one stream. Python check from the same wording: tmp/p210/p210b_c9check.py.
% What it computes, in the spec's words: 100 runs of the fine-tuning pass search on one stream, each run's Q taken from the partition it
% returns (row reading: the mask m == m.' is true where two nodes share a module), then the PR8a sum of the 100 Q values divided by 100.
% One run (section 3.3, qtype sta):
%   W0 = W * [W > 0], W1 = (-W) * [W < 0]; s0, s1 = PR8a sums of the column-major vectors; d0 = 1/s0, d1 = 1/(s0 + s1), then s0 = 1 and
%   d0 = 0 where s0 is 0, s1 = 1 and d1 = 0 where s1 is 0. M(i) = i. Knm(i, m) = row sums over the nodes of module m (here: W0, W1),
%   Kn = row sums of Knm (PR8c), Km = column sums of Knm (PR8b). Passes until a pass makes no move: one randperm(n) per pass; for each
%   node u in that order, ma = M(u) and dQ(j) = d0 * a0 - d1 * a1 with
%   a0 = ((Knm0(u,j) + W0(u,u)) - Knm0(u,ma)) - (Kn0(u) * ((Km0(j) + Kn0(u)) - Km0(ma))) / s0 (a1 the same with index 1 and s1);
%   dQ(ma) = 0; the first maximum; a move when it exceeds 1e-10: Knm(:, mb) += W(:, u), Knm(:, ma) -= W(:, u), Km(mb) += Kn(u),
%   Km(ma) -= Kn(u) (both indices), M(u) = mb. Final Q = d0 * PR8a(q0) - d1 * PR8a(q1) over all n^2 entries in column-major order,
%   q0(i,j) = W0(i,j) - (Kn0(i) * Kn0(j)) / s0 (likewise q1) multiplied by the mask.
n = size(W, 1);
W0 = W .* (W > 0);
W1 = (-W) .* (W < 0);
s0 = sum(W0(:));
s1 = sum(W1(:));
d0 = 1 / s0;
d1 = 1 / (s0 + s1);
if ~s0, s0 = 1; d0 = 0; end
if ~s1, s1 = 1; d1 = 0; end
Kn0 = sum(W0, 2); Km0_start = sum(W0, 1);
Kn1 = sum(W1, 2); Km1_start = sum(W1, 1);
sumq = zeros(100, 1);
for rr = 1:100
    M = (1:n).';
    Knm0 = W0; Knm1 = W1;
    Km0 = Km0_start; Km1 = Km1_start;
    moved = true;
    while moved
        moved = false;
        order = randperm(n);
        for u = order
            ma = M(u);
            a0 = ((Knm0(u, :) + W0(u, u)) - Knm0(u, ma)) - (Kn0(u) .* ((Km0 + Kn0(u)) - Km0(ma))) / s0;
            a1 = ((Knm1(u, :) + W1(u, u)) - Knm1(u, ma)) - (Kn1(u) .* ((Km1 + Kn1(u)) - Km1(ma))) / s1;
            dQ = d0 .* a0 - d1 .* a1;
            dQ(ma) = 0;
            [mx, mb] = max(dQ);
            if mx > 1e-10
                Knm0(:, mb) = Knm0(:, mb) + W0(:, u);
                Knm0(:, ma) = Knm0(:, ma) - W0(:, u);
                Knm1(:, mb) = Knm1(:, mb) + W1(:, u);
                Knm1(:, ma) = Knm1(:, ma) - W1(:, u);
                Km0(mb) = Km0(mb) + Kn0(u);
                Km0(ma) = Km0(ma) - Kn0(u);
                Km1(mb) = Km1(mb) + Kn1(u);
                Km1(ma) = Km1(ma) - Kn1(u);
                M(u) = mb;
                moved = true;
            end
        end
    end
    mask = (M == M.');
    q0 = (W0 - (Kn0 .* Kn0.') / s0) .* mask;
    q1 = (W1 - (Kn1 .* Kn1.') / s1) .* mask;
    sumq(rr) = d0 * sum(q0(:)) - d1 * sum(q1(:));
end
Q = sum(sumq) / 100;
end
