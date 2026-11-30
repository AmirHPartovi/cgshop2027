#include "Json.h"

#include <cctype>
#include <fstream>
#include <sstream>
#include <stdexcept>

namespace cgshop::solvers::scip {

namespace {

class JsonParser {
public:
    explicit JsonParser(const std::string& text, bool allow_duplicate_keys = false)
        : text_(text), allow_duplicate_keys_(allow_duplicate_keys)
    {
    }

    JsonValue parse()
    {
        skipWhitespace();
        JsonValue value = parseValue();
        skipWhitespace();
        if(position_ != text_.size())
            fail("trailing characters");
        return value;
    }

private:
    const std::string& text_;
    const bool allow_duplicate_keys_;
    std::size_t position_ = 0;

    [[noreturn]] void fail(const std::string& message) const
    {
        throw std::runtime_error("JSON parse error at byte " + std::to_string(position_) + ": " + message);
    }

    void skipWhitespace()
    {
        while(position_ < text_.size() &&
              (text_[position_] == ' ' || text_[position_] == '\n' ||
               text_[position_] == '\r' || text_[position_] == '\t'))
            ++position_;
    }

    bool consume(char expected)
    {
        if(position_ < text_.size() && text_[position_] == expected)
        {
            ++position_;
            return true;
        }
        return false;
    }

    JsonValue parseValue()
    {
        skipWhitespace();
        if(position_ >= text_.size())
            fail("unexpected end of input");
        char current = text_[position_];
        if(current == '{')
            return parseObject();
        if(current == '[')
            return parseArray();
        if(current == '"')
            return parseString();
        if(current == 't' || current == 'f')
            return parseBoolean();
        if(current == 'n')
            return parseNull();
        if(current == '-' || std::isdigit(static_cast<unsigned char>(current)))
            return parseNumber();
        fail("unexpected character");
    }

    JsonValue parseObject()
    {
        consume('{');
        JsonValue value;
        value.type = JsonValue::Type::Object;
        skipWhitespace();
        if(consume('}'))
            return value;
        while(true)
        {
            skipWhitespace();
            if(position_ >= text_.size() || text_[position_] != '"')
                fail("object key must be a string");
            JsonValue key = parseString();
            skipWhitespace();
            if(!consume(':'))
                fail("expected ':'");
            JsonValue member = parseValue();
            auto existing = value.object.find(key.string);
            if(existing != value.object.end())
            {
                if(!allow_duplicate_keys_)
                    fail("duplicate object key");
                existing->second = std::move(member);
            }
            else
                value.object.emplace(key.string, std::move(member));
            skipWhitespace();
            if(consume('}'))
                break;
            if(!consume(','))
                fail("expected ',' or '}'");
        }
        return value;
    }

    JsonValue parseArray()
    {
        consume('[');
        JsonValue value;
        value.type = JsonValue::Type::Array;
        skipWhitespace();
        if(consume(']'))
            return value;
        while(true)
        {
            value.array.push_back(parseValue());
            skipWhitespace();
            if(consume(']'))
                break;
            if(!consume(','))
                fail("expected ',' or ']'");
        }
        return value;
    }

    JsonValue parseString()
    {
        consume('"');
        std::string result;
        while(position_ < text_.size())
        {
            unsigned char current =
                static_cast<unsigned char>(text_[position_++]);
            if(current == '"')
            {
                JsonValue value;
                value.type = JsonValue::Type::String;
                value.string = std::move(result);
                return value;
            }
            if(current == '\\')
            {
                if(position_ >= text_.size())
                    fail("unfinished escape");
                char escaped = text_[position_++];
                switch(escaped)
                {
                    case '"': result.push_back('"'); break;
                    case '\\': result.push_back('\\'); break;
                    case '/': result.push_back('/'); break;
                    case 'b': result.push_back('\b'); break;
                    case 'f': result.push_back('\f'); break;
                    case 'n': result.push_back('\n'); break;
                    case 'r': result.push_back('\r'); break;
                    case 't': result.push_back('\t'); break;
                    case 'u':
                    {
                        std::uint32_t codepoint = parseHexQuad();
                        if(codepoint >= 0xd800U && codepoint <= 0xdbffU)
                        {
                            if(position_ + 2 > text_.size() ||
                               text_[position_] != '\\' ||
                               text_[position_ + 1] != 'u')
                                fail("unpaired high surrogate");
                            position_ += 2;
                            std::uint32_t low = parseHexQuad();
                            if(low < 0xdc00U || low > 0xdfffU)
                                fail("invalid surrogate pair");
                            codepoint = 0x10000U +
                                        ((codepoint - 0xd800U) << 10U) +
                                        (low - 0xdc00U);
                        }
                        else if(codepoint >= 0xdc00U && codepoint <= 0xdfffU)
                            fail("unpaired low surrogate");
                        appendUtf8(result, codepoint);
                        break;
                    }
                    default: fail("unsupported escape");
                }
            }
            else
            {
                if(current < 0x20U)
                    fail("control character in string");
                if(current < 0x80U)
                {
                    result.push_back(static_cast<char>(current));
                    continue;
                }

                std::uint32_t codepoint = 0;
                std::uint32_t minimum = 0;
                std::size_t continuation_count = 0;
                if(current >= 0xc2U && current <= 0xdfU)
                {
                    codepoint = current & 0x1fU;
                    minimum = 0x80U;
                    continuation_count = 1;
                }
                else if(current >= 0xe0U && current <= 0xefU)
                {
                    codepoint = current & 0x0fU;
                    minimum = 0x800U;
                    continuation_count = 2;
                }
                else if(current >= 0xf0U && current <= 0xf4U)
                {
                    codepoint = current & 0x07U;
                    minimum = 0x10000U;
                    continuation_count = 3;
                }
                else
                    fail("invalid UTF-8 leading byte");

                result.push_back(static_cast<char>(current));
                for(std::size_t i = 0; i < continuation_count; ++i)
                {
                    if(position_ >= text_.size())
                        fail("incomplete UTF-8 sequence");
                    unsigned char continuation =
                        static_cast<unsigned char>(text_[position_++]);
                    if((continuation & 0xc0U) != 0x80U)
                        fail("invalid UTF-8 continuation byte");
                    result.push_back(static_cast<char>(continuation));
                    codepoint = (codepoint << 6U) | (continuation & 0x3fU);
                }
                if(codepoint < minimum || codepoint > 0x10ffffU ||
                   (codepoint >= 0xd800U && codepoint <= 0xdfffU))
                    fail("invalid UTF-8 code point");
            }
        }
        fail("unterminated string");
    }

    std::uint32_t parseHexQuad()
    {
        if(position_ + 4 > text_.size())
            fail("incomplete Unicode escape");
        std::uint32_t result = 0;
        for(int i = 0; i < 4; ++i)
        {
            unsigned char digit = static_cast<unsigned char>(text_[position_++]);
            result <<= 4U;
            if(digit >= '0' && digit <= '9')
                result |= digit - '0';
            else if(digit >= 'a' && digit <= 'f')
                result |= digit - 'a' + 10U;
            else if(digit >= 'A' && digit <= 'F')
                result |= digit - 'A' + 10U;
            else
                fail("invalid Unicode escape");
        }
        return result;
    }

    static void appendUtf8(std::string& output, std::uint32_t codepoint)
    {
        if(codepoint <= 0x7fU)
            output.push_back(static_cast<char>(codepoint));
        else if(codepoint <= 0x7ffU)
        {
            output.push_back(static_cast<char>(0xc0U | (codepoint >> 6U)));
            output.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
        }
        else if(codepoint <= 0xffffU)
        {
            output.push_back(static_cast<char>(0xe0U | (codepoint >> 12U)));
            output.push_back(static_cast<char>(0x80U | ((codepoint >> 6U) & 0x3fU)));
            output.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
        }
        else
        {
            output.push_back(static_cast<char>(0xf0U | (codepoint >> 18U)));
            output.push_back(static_cast<char>(0x80U | ((codepoint >> 12U) & 0x3fU)));
            output.push_back(static_cast<char>(0x80U | ((codepoint >> 6U) & 0x3fU)));
            output.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
        }
    }

    JsonValue parseBoolean()
    {
        JsonValue value;
        value.type = JsonValue::Type::Boolean;
        if(text_.compare(position_, 4, "true") == 0)
        {
            position_ += 4;
            value.boolean = true;
            return value;
        }
        if(text_.compare(position_, 5, "false") == 0)
        {
            position_ += 5;
            value.boolean = false;
            return value;
        }
        fail("invalid boolean");
    }

    JsonValue parseNull()
    {
        if(text_.compare(position_, 4, "null") != 0)
            fail("invalid null");
        position_ += 4;
        return JsonValue{};
    }

    JsonValue parseNumber()
    {
        std::size_t start = position_;
        if(text_[position_] == '-')
            ++position_;
        if(position_ >= text_.size())
            fail("invalid number");
        if(text_[position_] == '0')
            ++position_;
        else
        {
            if(!std::isdigit(static_cast<unsigned char>(text_[position_])))
                fail("invalid number");
            while(position_ < text_.size() &&
                  std::isdigit(static_cast<unsigned char>(text_[position_])))
                ++position_;
        }
        if(position_ < text_.size() && text_[position_] == '.')
        {
            ++position_;
            if(position_ >= text_.size() ||
               !std::isdigit(static_cast<unsigned char>(text_[position_])))
                fail("invalid fraction");
            while(position_ < text_.size() &&
                  std::isdigit(static_cast<unsigned char>(text_[position_])))
                ++position_;
        }
        if(position_ < text_.size() &&
           (text_[position_] == 'e' || text_[position_] == 'E'))
        {
            ++position_;
            if(position_ < text_.size() &&
               (text_[position_] == '+' || text_[position_] == '-'))
                ++position_;
            if(position_ >= text_.size() ||
               !std::isdigit(static_cast<unsigned char>(text_[position_])))
                fail("invalid exponent");
            while(position_ < text_.size() &&
                  std::isdigit(static_cast<unsigned char>(text_[position_])))
                ++position_;
        }
        JsonValue value;
        value.type = JsonValue::Type::Number;
        value.number = text_.substr(start, position_ - start);
        return value;
    }
};

} // namespace

const JsonValue& JsonValue::at(const std::string& key) const
{
    if(type != Type::Object)
        throw std::runtime_error("JSON value is not an object");
    auto found = object.find(key);
    if(found == object.end())
        throw std::runtime_error("missing JSON key: " + key);
    return found->second;
}

const JsonValue& JsonValue::index(std::size_t position) const
{
    if(type != Type::Array)
        throw std::runtime_error("JSON value is not an array");
    if(position >= array.size())
        throw std::runtime_error("JSON array index out of range");
    return array[position];
}

JsonValue parse_json(const std::string& text)
{
    return JsonParser(text).parse();
}

JsonValue parse_json_allow_duplicate_keys(const std::string& text)
{
    return JsonParser(text, true).parse();
}

JsonValue parse_json_file(const std::string& path)
{
    std::ifstream input(path, std::ios::binary);
    if(!input)
        throw std::runtime_error("cannot open JSON file: " + path);
    std::ostringstream buffer;
    buffer << input.rdbuf();
    if(!input.good() && !input.eof())
        throw std::runtime_error("cannot read JSON file: " + path);
    return parse_json(buffer.str());
}

std::string json_escape_string(const std::string& value)
{
    std::ostringstream result;
    result << '"';
    static const char digits[] = "0123456789abcdef";
    for(unsigned char character : value)
    {
        switch(character)
        {
            case '"': result << "\\\""; break;
            case '\\': result << "\\\\"; break;
            case '\b': result << "\\b"; break;
            case '\f': result << "\\f"; break;
            case '\n': result << "\\n"; break;
            case '\r': result << "\\r"; break;
            case '\t': result << "\\t"; break;
            default:
                if(character < 0x20U)
                    result << "\\u00" << digits[(character >> 4U) & 0x0fU]
                           << digits[character & 0x0fU];
                else
                    result << static_cast<char>(character);
        }
    }
    result << '"';
    return result.str();
}

} // namespace cgshop::solvers::scip
