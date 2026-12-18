function Q = p210_core_c7(W)
% C7 (menu modularity_louvain_QOut_und_sign), the engine's function (DEVIATIONS 51): the mean of the 100 Q values of the signed sibling, one stream
sum_q = zeros(100, 1);
for iter = 1:100
    [~, q] = modularity_louvain_und_sign(W);
    sum_q(iter) = q;
end
Q = mean(sum_q);
end
