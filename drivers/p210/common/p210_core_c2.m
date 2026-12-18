function M = p210_core_c2(W)
% C2 (menu modularity_louvain_und), the engine's function (DEVIATIONS 41): BCT 2019 community_louvain, gamma 1, singleton start, negative_asym
M = community_louvain(W, 1, [], 'negative_asym');
end
