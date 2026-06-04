;;; Directory Local Variables
;;; For more information see (info "(emacs) Directory Variables")

;;; Commentary:

;; .dir-locals.el for use with the Emacs Eglot LSP client and
;; python-lsp-server (pylsp) LSP server v1.10.0.

;; Default values in accordance with
;; https://github.com/python-lsp/python-lsp-server/blob/v1.10.0/CONFIGURATION.md
;; (or commit 2a5a953).  A value of null means we do not set a value and
;; therefore use the plugin's default value.

;; The recommended format for the `eglot-workspace-configuration' variable
;; value is a property list (plist for short):
;;
;; (:server plist…)
;;
;; Here :server identifies a particular language server and plist is the
;; corresponding keyword-value property list of one or more parameter
;; settings for that server, serialized by Eglot as a JSON object.
;; plist may be arbitrarily complex, generally containing other
;; keyword-value property sublists corresponding to JSON subobjects.

;; The JSON values are represented by Emacs Lisp values as follows:

;; JSON                         | Emacs Lisp
;; ------------------------------------------------
;; :true i.e. true              | t
;; :false i.e. false            | :json-false
;; :null i.e. null              | nil
;; :[] i.e. [] the empty array  | []*
;; :{} i.e. {} the empty object | eglot-{}**

;; * Lisp array elements should not be comma separated as they are in a
;; JSON array.
;; ** Must be evaluated via a backquote or `list'
;; e.g. `(:pylsp (:plugins (:jedi (:env_vars ,eglot-{})))) or
;;       (list :pylsp (list :plugins (list :jedi (list :env_vars eglot-{}))))

;;; How to Use:

;; 1. Place this file in your project directory.
;; 2. Adjust settings as desired.  Inline comments below indicate the
;; expected type, possible values if appropriate and default pylsp value
;; for each configuration setting.

;;; Code:

((python-mode
  . ((eglot-workspace-configuration
      . (:pylsp (:plugins (
                           :rope_autoimport
                           (:code_actions (:enabled t) ; boolean: true (default) or false
                            :completions (:enabled t) ; boolean: true (default) or false
                            :enabled t ; boolean: true or false (default)
                            :memory t) ; boolean: true or false (default)
)))))))

