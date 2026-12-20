function varargout = ylim(varargin)
% P2-08 battery: display only (the permutation test draws a marker line at the axis limits); returns a fixed pair, which nothing uses.
varargout = cell(1, nargout);
if nargout > 0, varargout{1} = [0 1]; end
end
