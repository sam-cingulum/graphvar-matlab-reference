function Q = p210_core_c9(W)
% C9 (menu modularity_finetune_QOut_und_sign), the engine's function (DEVIATIONS 50): 100 calls of the fine-tuning item on one stream;
% each Q is GraphVar's own sum with the mask taken from the returned partition (the row reading of the module indices), then the mean
n = size(W, 1);
sum_q = zeros(100, 1);
for iter = 1:100
    Ci = modularity_finetune_und_sign(W);
    Ci = Ci(:);
    W0 = W .* (W > 0);
    W1 = -W .* (W < 0);
    s0 = sum(W0(:));
    s1 = sum(W1(:));
    d0 = 1 / s0;
    d1 = 1 / (s0 + s1);
    if ~s0
        s0 = 1;
        d0 = 0;
    end
    if ~s1
        s1 = 1;
        d1 = 0;
    end
    Kn0 = sum(W0, 2);
    Kn1 = sum(W1, 2);
    mask = (Ci == Ci.');
    Q0 = (W0 - (Kn0 * Kn0.') / s0) .* mask;
    Q1 = (W1 - (Kn1 * Kn1.') / s1) .* mask;
    sum_q(iter) = d0 * sum(Q0(:)) - d1 * sum(Q1(:));
end
Q = mean(sum_q);
end
