(function () {
    var args = __ARGUMENTS__;

    function encode(value) {
        if (value == null) return "null";
        if (typeof value === "number") return isFinite(value) ? String(value) : "null";
        if (typeof value === "boolean") return String(value);
        if (typeof value === "string") {
            var result = '"';
            for (var i = 0; i < value.length; i++) {
                var code = value.charCodeAt(i);
                result += code < 32 || code === 34 || code === 92 ?
                    "\\u" + ("0000" + code.toString(16)).slice(-4) : value.charAt(i);
            }
            return result + '"';
        }

        var fields = [];
        var type = Object.prototype.toString.call(value);
        if (type === "[object Array]") {
            for (var index = 0; index < value.length; index++) fields.push(encode(value[index]));
            return "[" + fields.join(",") + "]";
        }
        if (type !== "[object Object]") throw new Error("JSX must return a JSON value.");
        for (var key in value) {
            if (Object.prototype.hasOwnProperty.call(value, key)) {
                fields.push(encode(key) + ":" + encode(value[key]));
            }
        }
        return "{" + fields.join(",") + "}";
    }

    return encode((function (args) {
        // __JSX_BODY__
    })(args));
})()
