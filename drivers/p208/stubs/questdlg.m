function answer = questdlg(question, dlgtitle, varargin)
% P2-08 battery: recording stub for MATLAB's questdlg; display only, nothing is computed. Every call is logged in P208.dlg. The answers are
% those of P2-10 section 6 (the negative-weights dialog is answered Continue); the modularity-algorithm dialog (Plot_HZ, pre-calculated
% groups) is answered with the algorithm of the job (P208.alg); every other dialog offers Cancel only.
global P208
btn = varargin;
if strcmp(dlgtitle, 'Found negative Values')
    answer = 'Continue';
elseif strcmp(dlgtitle, 'Modularity')
    answer = P208.alg;
else
    answer = 'Cancel';
end
P208.dlg{end+1} = struct('fn', 'questdlg', 'title', dlgtitle, 'text', question, 'buttons', {btn}, 'answer', answer);
end
