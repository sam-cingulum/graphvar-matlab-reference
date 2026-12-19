function answer = questdlg(question, dlgtitle, varargin)
% Negative-zero battery: recording stub for MATLAB's questdlg, answering as P2-10's stub does: the negative-weights dialog is answered
% Continue; every other dialog is answered Cancel. Every call is logged (text, title, buttons) in NZ.dlg.
global NZ
btn = varargin;
if strcmp(dlgtitle, 'Found negative Values')
    answer = 'Continue';
else
    answer = 'Cancel';
end
NZ.dlg{end+1} = struct('fn', 'questdlg', 'title', dlgtitle, 'text', question, 'buttons', {btn}, 'answer', answer);
end
