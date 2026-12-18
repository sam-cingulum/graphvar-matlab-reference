function answer = questdlg(question, dlgtitle, varargin)
% P2-10 battery: recording stub for MATLAB's questdlg. Every call is logged (text, title, buttons) in P210.dlg. The answer is the one the
% engine's rule gives: the negative-weights dialog is answered Continue (the engine runs and warns, P1-01); the zero-mean normalisation
% dialog is answered Cancel (the engine refuses, P2-05 section 6.3); every other dialog offers Cancel only.
global P210
btn = varargin;
if strcmp(dlgtitle, 'Found negative Values')
    answer = 'Continue';
elseif strcmp(dlgtitle, 'Normalization Error')
    answer = 'Cancel';
else
    answer = 'Cancel';
end
P210.dlg{end+1} = struct('fn', 'questdlg', 'title', dlgtitle, 'text', question, 'buttons', {btn}, 'answer', answer);
end
